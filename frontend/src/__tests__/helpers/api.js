/**
 * The store's `apiRequest`, over whatever `global.fetch` the test installed:
 * the parsed body, or an Error with the server's sentence.
 */
export const apiRequest = async (url, options) => {
  const response = await global.fetch(url, options);
  const body = await response.json();
  if (!response.ok) throw new Error(body?.detail || 'Request failed');
  return body;
};
