import React from 'react';
import { ImagePicker, ImagePickerProps } from './ImagePicker';

export type MediaCaptureControlProps = ImagePickerProps;

/**
 * Backwards-compatible wrapper around the shared ImagePicker (PRP-CAP-040).
 */
export const MediaCaptureControl: React.FC<MediaCaptureControlProps> = (props) => {
  return <ImagePicker {...props} />;
};
