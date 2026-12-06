import React from 'react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { I18nProvider } from '../i18n/I18nContext';
import { clearImageSearchConfigCache, ImagePicker } from '../components/ImagePicker';
import * as mediaApi from '../api/media';

vi.mock('../api/media', () => ({
  fetchEntityMedia: vi.fn(),
  fetchImageSearchConfig: vi.fn(),
  searchRepresentativeImages: vi.fn(),
  importRepresentativeImage: vi.fn(),
  uploadMedia: vi.fn(),
  setPrimaryMedia: vi.fn(),
  deleteMedia: vi.fn(),
  setPrimary: vi.fn(),
}));

function renderWithI18n(ui: React.ReactElement) {
  return render(<I18nProvider>{ui}</I18nProvider>);
}

describe('ImagePicker (PRP-CAP-040)', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    clearImageSearchConfigCache();
    vi.mocked(mediaApi.fetchEntityMedia).mockResolvedValue([]);
    vi.mocked(mediaApi.fetchImageSearchConfig).mockResolvedValue({
      enabled: true,
      provider: 'wikimedia',
      missing_credentials: false,
    });
  });

  it('never transmits entityTitle externally on render or title updates until user explicitly clicks Search', async () => {
    const { rerender } = renderWithI18n(
      <ImagePicker spaceId="space-1" entityTitle="Cordless Drill" />
    );

    await waitFor(() => {
      expect(screen.getByTestId('image-picker-search-toggle-btn')).toBeInTheDocument();
    });

    // Changing entityTitle must NEVER trigger an external search
    rerender(
      <I18nProvider>
        <ImagePicker spaceId="space-1" entityTitle="DeWalt 18V Hammer Drill" />
      </I18nProvider>
    );
    expect(mediaApi.searchRepresentativeImages).not.toHaveBeenCalled();

    // Opening the search panel pre-fills the input from entityTitle, still without firing search
    fireEvent.click(screen.getByTestId('image-picker-search-toggle-btn'));
    const input = screen.getByTestId('image-picker-search-input') as HTMLInputElement;
    expect(input.value).toBe('DeWalt 18V Hammer Drill');
    expect(mediaApi.searchRepresentativeImages).not.toHaveBeenCalled();

    // User can modify the query and explicitly submit
    vi.mocked(mediaApi.searchRepresentativeImages).mockResolvedValue({
      provider: 'wikimedia',
      query: 'power drill',
      page: 1,
      results: [],
    });
    fireEvent.change(input, { target: { value: 'power drill' } });
    fireEvent.click(screen.getByTestId('image-picker-search-submit-btn'));

    await waitFor(() => {
      expect(mediaApi.searchRepresentativeImages).toHaveBeenCalledWith('space-1', 'power drill', {
        limit: 12,
        page: 1,
      });
    });
  });

  it('requires explicit confirmation before associating a search result and closes on Escape', async () => {
    vi.mocked(mediaApi.searchRepresentativeImages).mockResolvedValue({
      provider: 'wikimedia',
      query: 'Hammer',
      page: 1,
      results: [
        {
          selection_token: 'tok-1234567890abcdef',
          provider: 'wikimedia',
          title: 'Claw Hammer',
          preview_url: '/api/spaces/space-1/media/image-search/preview?token=tok',
          author: 'Jane Doe',
          license: 'CC BY-SA 4.0',
          attribution: 'Jane Doe · CC BY-SA 4.0',
        },
      ],
    });
    vi.mocked(mediaApi.importRepresentativeImage).mockResolvedValue({
      id: 'media-1',
      space_id: 'space-1',
      item_id: 'item-1',
      media_kind: 'IMAGE',
      image_origin: 'REPRESENTATIVE',
      mime_type: 'image/webp',
      byte_size: 1024,
      is_primary: true,
      content_url: '/api/spaces/space-1/media/media-1/content',
      thumbnail_url: '/api/spaces/space-1/media/media-1/thumbnail',
      source_provider: 'wikimedia',
      source_author: 'Jane Doe',
      source_license: 'CC BY-SA 4.0',
      points_awarded: 1,
      created_at: new Date().toISOString(),
    });

    renderWithI18n(
      <ImagePicker spaceId="space-1" itemId="item-1" entityTitle="Hammer" />
    );

    await waitFor(() => {
      expect(screen.getByTestId('image-picker-search-toggle-btn')).toBeInTheDocument();
    });

    fireEvent.click(screen.getByTestId('image-picker-search-toggle-btn'));
    fireEvent.click(screen.getByTestId('image-picker-search-submit-btn'));

    const card = await screen.findByTestId('image-picker-result-card');
    fireEvent.click(card);

    // Selecting does NOT import yet — confirmation bar appears
    expect(mediaApi.importRepresentativeImage).not.toHaveBeenCalled();
    expect(screen.getByTestId('image-picker-confirm-bar')).toBeInTheDocument();

    // Pressing Escape closes the search panel without importing
    fireEvent.keyDown(window, { key: 'Escape' });
    await waitFor(() => {
      expect(screen.queryByTestId('image-picker-search-panel')).not.toBeInTheDocument();
    });
    expect(mediaApi.importRepresentativeImage).not.toHaveBeenCalled();

    // Re-open, search, select, and explicitly confirm
    fireEvent.click(screen.getByTestId('image-picker-search-toggle-btn'));
    fireEvent.click(screen.getByTestId('image-picker-search-submit-btn'));
    fireEvent.click(await screen.findByTestId('image-picker-result-card'));
    fireEvent.click(screen.getByTestId('image-picker-confirm-btn'));

    await waitFor(() => {
      expect(mediaApi.importRepresentativeImage).toHaveBeenCalledWith('space-1', {
        selectionToken: 'tok-1234567890abcdef',
        itemId: 'item-1',
        containerId: undefined,
        recipeId: undefined,
        taskDefinitionId: undefined,
      });
    });
  });

  it('hides Search button when disabled while preserving Camera and Upload inputs', async () => {
    vi.mocked(mediaApi.fetchImageSearchConfig).mockResolvedValue({
      enabled: false,
      provider: null,
      missing_credentials: false,
    });

    renderWithI18n(<ImagePicker spaceId="space-disabled" entityTitle="Wrench" />);

    await waitFor(() => {
      expect(mediaApi.fetchImageSearchConfig).toHaveBeenCalledWith('space-disabled');
    });

    expect(screen.queryByTestId('image-picker-search-toggle-btn')).not.toBeInTheDocument();
    const cameraInput = screen.getByTestId('media-capture-file-input');
    const uploadInput = screen.getByTestId('image-picker-upload-input');
    expect(cameraInput).toHaveAttribute('capture', 'environment');
    expect(uploadInput).not.toHaveAttribute('capture');
  });

  it('distinguishes REPRESENTATIVE attachments from ACTUAL_PHOTO and shows license metadata', async () => {
    vi.mocked(mediaApi.fetchEntityMedia).mockResolvedValue([
      {
        id: 'att-rep',
        space_id: 'space-1',
        item_id: 'item-1',
        media_kind: 'IMAGE',
        image_origin: 'REPRESENTATIVE',
        mime_type: 'image/webp',
        byte_size: 2048,
        is_primary: true,
        content_url: '/content/rep',
        thumbnail_url: '/thumb/rep',
        source_provider: 'wikimedia',
        source_author: 'Alex Smith',
        source_license: 'CC0 1.0',
        created_at: new Date().toISOString(),
      },
      {
        id: 'att-real',
        space_id: 'space-1',
        item_id: 'item-1',
        media_kind: 'IMAGE',
        image_origin: 'ACTUAL_PHOTO',
        mime_type: 'image/webp',
        byte_size: 3072,
        is_primary: false,
        content_url: '/content/real',
        thumbnail_url: '/thumb/real',
        created_at: new Date().toISOString(),
      },
    ]);

    renderWithI18n(<ImagePicker spaceId="space-1" itemId="item-1" entityTitle="Saw" />);

    await waitFor(() => {
      expect(screen.getByTestId('media-attachment-card-att-rep')).toBeInTheDocument();
    });

    expect(screen.getByTestId('media-representative-badge-att-rep')).toBeInTheDocument();
    expect(screen.queryByTestId('media-representative-badge-att-real')).not.toBeInTheDocument();
    expect(screen.getByText('CC0 1.0')).toBeInTheDocument();
  });
});
