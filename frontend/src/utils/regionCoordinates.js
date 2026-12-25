export function displayToImagePoint(point, displaySize, imageSize) {
  if (displaySize.width <= 0 || displaySize.height <= 0) {
    throw new RangeError("Canvas dimensions must be greater than zero.");
  }

  return {
    x: Math.max(
      0,
      Math.min(
        imageSize.width - 1,
        Math.round((point.x / displaySize.width) * imageSize.width),
      ),
    ),
    y: Math.max(
      0,
      Math.min(
        imageSize.height - 1,
        Math.round((point.y / displaySize.height) * imageSize.height),
      ),
    ),
  };
}

export function imageToDisplayPoint(point, displaySize, imageSize) {
  return {
    x: (point.x / imageSize.width) * displaySize.width,
    y: (point.y / imageSize.height) * displaySize.height,
  };
}
