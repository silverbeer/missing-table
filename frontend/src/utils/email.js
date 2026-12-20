/** Whether this looks like an email address; the API uses the same rule. */
export const isEmail = value =>
  /^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$/.test(value);
