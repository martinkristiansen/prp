from __future__ import annotations

import json
import uuid
from flask import Blueprint, jsonify, request
from pydantic import ValidationError

from app.core.authorization import authorize_space_access
from app.core.module_registry import require_module_enabled
from app.database import get_db_session
from app.schemas.common import clean_iso_date_str
from app.schemas.food import (
    MealPlanEntryCreate,
    MealPlanEntryUpdate,
    MealPlanShopMissingRequest,
    RecipeCookRequest,
    RecipeCreate,
    RecipeCreateTaskRequest,
    RecipeShopMissingRequest,
    RecipeUpdate,
)
from app.services.recipes import (
    RecipeNotFoundError,
    RecipeValidationError,
    cook_recipe,
    create_meal_plan_entry,
    create_recipe,
    create_task_from_recipe,
    delete_meal_plan_entry,
    delete_recipe,
    get_recipe,
    list_meal_plan_entries,
    list_recipes,
    seed_starter_recipes,
    shop_missing_for_meal_plan,
    shop_missing_for_recipe,
    update_meal_plan_entry,
    update_recipe,
)

recipes_bp = Blueprint("recipes", __name__)


@recipes_bp.route("/api/spaces/<uuid:space_id>/recipes", methods=["GET"])
def get_recipes_route(space_id: uuid.UUID):
    session = get_db_session()
    authorize_space_access(session, space_id, required_capability="space:read", required_module="food")

    servings_raw = request.args.get("servings")
    servings: int | None = None
    if servings_raw and servings_raw.strip():
        try:
            servings = int(servings_raw.strip())
            if servings < 1 or servings > 50:
                raise ValueError()
        except ValueError:
            return jsonify({"error": "servings must be an integer between 1 and 50"}), 400

    max_prep_raw = request.args.get("max_prep_minutes")
    max_prep: int | None = None
    if max_prep_raw and max_prep_raw.strip():
        try:
            max_prep = int(max_prep_raw.strip())
            if max_prep < 1:
                raise ValueError()
        except ValueError:
            return jsonify({"error": "max_prep_minutes must be a positive integer"}), 400

    exclude_raw = request.args.get("exclude_allergens", "")
    exclude_allergens = [p.strip().lower() for p in exclude_raw.split(",") if p.strip()]
    allow_unverified = request.args.get("allow_unverified_allergens", "").strip().lower() in (
        "1",
        "true",
        "yes",
    )
    include_archived = request.args.get("include_archived", "").strip().lower() in ("1", "true", "yes")
    sort_mode = request.args.get("sort", "suggested").strip().lower()

    results = list_recipes(
        session=session,
        space_id=space_id,
        servings=servings,
        search=request.args.get("q") or request.args.get("search"),
        category=request.args.get("category"),
        max_prep_minutes=max_prep,
        exclude_allergens=exclude_allergens,
        allow_unverified_allergens=allow_unverified,
        include_archived=include_archived,
        sort=sort_mode,
    )
    return jsonify([r.model_dump(mode="json") for r in results]), 200


@recipes_bp.route("/api/spaces/<uuid:space_id>/recipes", methods=["POST"])
def create_recipe_route(space_id: uuid.UUID):
    session = get_db_session()
    user, _ = authorize_space_access(session, space_id, required_capability="space:write", required_module="food")

    data = request.get_json(silent=True)
    if data is None:
        return jsonify({"error": "Invalid or missing JSON payload"}), 400

    try:
        payload = RecipeCreate.model_validate(data)
    except ValidationError as exc:
        return jsonify({"error": "Validation failed", "details": json.loads(exc.json())}), 422

    try:
        out = create_recipe(session=session, space_id=space_id, actor_id=user.id, payload=payload)
        session.commit()
        return jsonify(out.model_dump(mode="json")), 201
    except RecipeValidationError as exc:
        session.rollback()
        return jsonify({"error": str(exc)}), 400
    except Exception:
        session.rollback()
        raise


@recipes_bp.route("/api/spaces/<uuid:space_id>/recipes/seed", methods=["POST"])
def seed_recipes_route(space_id: uuid.UUID):
    session = get_db_session()
    user, _ = authorize_space_access(session, space_id, required_capability="space:write", required_module="food")

    try:
        res = seed_starter_recipes(session=session, space_id=space_id, actor_id=user.id)
        session.commit()
        return jsonify(res), 200
    except Exception:
        session.rollback()
        raise


@recipes_bp.route("/api/spaces/<uuid:space_id>/recipes/<uuid:recipe_id>", methods=["GET"])
def get_recipe_route(space_id: uuid.UUID, recipe_id: uuid.UUID):
    session = get_db_session()
    authorize_space_access(session, space_id, required_capability="space:read", required_module="food")

    servings_raw = request.args.get("servings")
    servings: int | None = None
    if servings_raw and servings_raw.strip():
        try:
            servings = int(servings_raw.strip())
            if servings < 1 or servings > 50:
                raise ValueError()
        except ValueError:
            return jsonify({"error": "servings must be an integer between 1 and 50"}), 400

    try:
        out = get_recipe(session=session, space_id=space_id, recipe_id=recipe_id, servings=servings)
        return jsonify(out.model_dump(mode="json")), 200
    except RecipeNotFoundError as exc:
        return jsonify({"error": str(exc)}), 404


@recipes_bp.route("/api/spaces/<uuid:space_id>/recipes/<uuid:recipe_id>", methods=["PATCH"])
def update_recipe_route(space_id: uuid.UUID, recipe_id: uuid.UUID):
    session = get_db_session()
    user, _ = authorize_space_access(session, space_id, required_capability="space:write", required_module="food")

    data = request.get_json(silent=True)
    if data is None:
        return jsonify({"error": "Invalid or missing JSON payload"}), 400

    try:
        payload = RecipeUpdate.model_validate(data)
    except ValidationError as exc:
        return jsonify({"error": "Validation failed", "details": json.loads(exc.json())}), 422

    try:
        out = update_recipe(
            session=session,
            space_id=space_id,
            actor_id=user.id,
            recipe_id=recipe_id,
            payload=payload,
        )
        session.commit()
        return jsonify(out.model_dump(mode="json")), 200
    except RecipeNotFoundError as exc:
        session.rollback()
        return jsonify({"error": str(exc)}), 404
    except RecipeValidationError as exc:
        session.rollback()
        return jsonify({"error": str(exc)}), 400
    except Exception:
        session.rollback()
        raise


@recipes_bp.route("/api/spaces/<uuid:space_id>/recipes/<uuid:recipe_id>", methods=["DELETE"])
def delete_recipe_route(space_id: uuid.UUID, recipe_id: uuid.UUID):
    session = get_db_session()
    user, _ = authorize_space_access(session, space_id, required_capability="space:write", required_module="food")

    try:
        delete_recipe(session=session, space_id=space_id, actor_id=user.id, recipe_id=recipe_id)
        session.commit()
        return jsonify({"status": "deleted", "recipe_id": str(recipe_id)}), 200
    except RecipeNotFoundError as exc:
        session.rollback()
        return jsonify({"error": str(exc)}), 404
    except Exception:
        session.rollback()
        raise


@recipes_bp.route("/api/spaces/<uuid:space_id>/recipes/<uuid:recipe_id>/shop-missing", methods=["POST"])
def shop_missing_recipe_route(space_id: uuid.UUID, recipe_id: uuid.UUID):
    session = get_db_session()
    user, _ = authorize_space_access(session, space_id, required_capability="space:write", required_module="food")
    require_module_enabled(space_id, "procurement", session=session)

    data = request.get_json(silent=True) or {}
    try:
        payload = RecipeShopMissingRequest.model_validate(data)
    except ValidationError as exc:
        return jsonify({"error": "Validation failed", "details": json.loads(exc.json())}), 422

    try:
        out = shop_missing_for_recipe(
            session=session,
            space_id=space_id,
            actor_id=user.id,
            recipe_id=recipe_id,
            payload=payload,
        )
        session.commit()
        return jsonify(out.model_dump(mode="json")), 200
    except RecipeNotFoundError as exc:
        session.rollback()
        return jsonify({"error": str(exc)}), 404
    except RecipeValidationError as exc:
        session.rollback()
        return jsonify({"error": str(exc)}), 400
    except Exception:
        session.rollback()
        raise


@recipes_bp.route("/api/spaces/<uuid:space_id>/recipes/<uuid:recipe_id>/cook", methods=["POST"])
def cook_recipe_route(space_id: uuid.UUID, recipe_id: uuid.UUID):
    session = get_db_session()
    user, _ = authorize_space_access(session, space_id, required_capability="space:write", required_module="food")

    data = request.get_json(silent=True) or {}
    try:
        payload = RecipeCookRequest.model_validate(data)
    except ValidationError as exc:
        return jsonify({"error": "Validation failed", "details": json.loads(exc.json())}), 422

    try:
        out = cook_recipe(
            session=session,
            space_id=space_id,
            actor_id=user.id,
            recipe_id=recipe_id,
            payload=payload,
        )
        session.commit()
        return jsonify(out.model_dump(mode="json")), 200
    except RecipeNotFoundError as exc:
        session.rollback()
        return jsonify({"error": str(exc)}), 404
    except RecipeValidationError as exc:
        session.rollback()
        return jsonify({"error": str(exc)}), 400
    except Exception:
        session.rollback()
        raise


@recipes_bp.route("/api/spaces/<uuid:space_id>/recipes/<uuid:recipe_id>/create-task", methods=["POST"])
def create_task_from_recipe_route(space_id: uuid.UUID, recipe_id: uuid.UUID):
    session = get_db_session()
    user, _ = authorize_space_access(session, space_id, required_capability="space:write", required_module="food")
    require_module_enabled(space_id, "tasks", session=session)

    data = request.get_json(silent=True) or {}
    try:
        payload = RecipeCreateTaskRequest.model_validate(data)
    except ValidationError as exc:
        return jsonify({"error": "Validation failed", "details": json.loads(exc.json())}), 422

    try:
        out = create_task_from_recipe(
            session=session,
            space_id=space_id,
            actor_id=user.id,
            recipe_id=recipe_id,
            payload=payload,
        )
        session.commit()
        return jsonify(out.model_dump(mode="json")), 200
    except RecipeNotFoundError as exc:
        session.rollback()
        return jsonify({"error": str(exc)}), 404
    except RecipeValidationError as exc:
        session.rollback()
        return jsonify({"error": str(exc)}), 400
    except Exception:
        session.rollback()
        raise


@recipes_bp.route("/api/spaces/<uuid:space_id>/meal-plan", methods=["GET"])
def get_meal_plan_route(space_id: uuid.UUID):
    session = get_db_session()
    authorize_space_access(session, space_id, required_capability="space:read", required_module="food")

    try:
        date_from = clean_iso_date_str(request.args.get("date_from"), field_name="date_from")
        date_to = clean_iso_date_str(request.args.get("date_to"), field_name="date_to")
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400

    entries = list_meal_plan_entries(
        session=session,
        space_id=space_id,
        date_from=date_from,
        date_to=date_to,
    )
    return jsonify([e.model_dump(mode="json") for e in entries]), 200


@recipes_bp.route("/api/spaces/<uuid:space_id>/meal-plan", methods=["POST"])
def create_meal_plan_route(space_id: uuid.UUID):
    session = get_db_session()
    user, _ = authorize_space_access(session, space_id, required_capability="space:write", required_module="food")

    data = request.get_json(silent=True)
    if data is None:
        return jsonify({"error": "Invalid or missing JSON payload"}), 400

    try:
        payload = MealPlanEntryCreate.model_validate(data)
    except ValidationError as exc:
        return jsonify({"error": "Validation failed", "details": json.loads(exc.json())}), 422

    try:
        out = create_meal_plan_entry(session=session, space_id=space_id, actor_id=user.id, payload=payload)
        session.commit()
        return jsonify(out.model_dump(mode="json")), 201
    except RecipeValidationError as exc:
        session.rollback()
        return jsonify({"error": str(exc)}), 400
    except Exception:
        session.rollback()
        raise


@recipes_bp.route("/api/spaces/<uuid:space_id>/meal-plan/<uuid:entry_id>", methods=["PATCH"])
def update_meal_plan_route(space_id: uuid.UUID, entry_id: uuid.UUID):
    session = get_db_session()
    user, _ = authorize_space_access(session, space_id, required_capability="space:write", required_module="food")

    data = request.get_json(silent=True)
    if data is None:
        return jsonify({"error": "Invalid or missing JSON payload"}), 400

    try:
        payload = MealPlanEntryUpdate.model_validate(data)
    except ValidationError as exc:
        return jsonify({"error": "Validation failed", "details": json.loads(exc.json())}), 422

    try:
        out = update_meal_plan_entry(
            session=session,
            space_id=space_id,
            actor_id=user.id,
            entry_id=entry_id,
            payload=payload,
        )
        session.commit()
        return jsonify(out.model_dump(mode="json")), 200
    except RecipeNotFoundError as exc:
        session.rollback()
        return jsonify({"error": str(exc)}), 404
    except RecipeValidationError as exc:
        session.rollback()
        return jsonify({"error": str(exc)}), 400
    except Exception:
        session.rollback()
        raise


@recipes_bp.route("/api/spaces/<uuid:space_id>/meal-plan/<uuid:entry_id>", methods=["DELETE"])
def delete_meal_plan_route(space_id: uuid.UUID, entry_id: uuid.UUID):
    session = get_db_session()
    user, _ = authorize_space_access(session, space_id, required_capability="space:write", required_module="food")

    try:
        delete_meal_plan_entry(session=session, space_id=space_id, actor_id=user.id, entry_id=entry_id)
        session.commit()
        return jsonify({"status": "deleted", "entry_id": str(entry_id)}), 200
    except RecipeNotFoundError as exc:
        session.rollback()
        return jsonify({"error": str(exc)}), 404
    except Exception:
        session.rollback()
        raise


@recipes_bp.route("/api/spaces/<uuid:space_id>/meal-plan/shop-missing", methods=["POST"])
def shop_missing_meal_plan_route(space_id: uuid.UUID):
    session = get_db_session()
    user, _ = authorize_space_access(session, space_id, required_capability="space:write", required_module="food")
    require_module_enabled(space_id, "procurement", session=session)

    data = request.get_json(silent=True) or {}
    try:
        payload = MealPlanShopMissingRequest.model_validate(data)
    except ValidationError as exc:
        return jsonify({"error": "Validation failed", "details": json.loads(exc.json())}), 422

    try:
        out = shop_missing_for_meal_plan(
            session=session,
            space_id=space_id,
            actor_id=user.id,
            payload=payload,
        )
        session.commit()
        return jsonify(out.model_dump(mode="json")), 200
    except RecipeValidationError as exc:
        session.rollback()
        return jsonify({"error": str(exc)}), 400
    except Exception:
        session.rollback()
        raise
