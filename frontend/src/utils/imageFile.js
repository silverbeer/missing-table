const TYPES = ['image/png', 'image/jpeg', 'image/jpg'];
const MAX_MB = 2;

/** What is wrong with a chosen logo, or null when the server will take it. */
export const logoProblem = file => {
  if (!TYPES.includes(file.type))
    return 'Invalid file type. Please select a PNG or JPG image.';
  const mb = file.size / 1024 / 1024;
  if (mb > MAX_MB)
    return `File too large. Maximum size is ${MAX_MB}MB. Your file: ${mb.toFixed(2)}MB`;
  return null;
};
