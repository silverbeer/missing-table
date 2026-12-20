/**
 * Ask a question, or say what happened, from anywhere (SB-2252). Replaces the
 * browser's `confirm()` and `alert()`; `ui/AppMessages` in App.vue draws both.
 *
 *   if (!(await ask({ title: 'Delete season?', danger: true }))) return;
 *   tell('Season deleted.');
 *   tell(err.message, 'danger');
 */
import { reactive } from 'vue';

const GOOD_NEWS_MS = 5000;

export const messages = reactive({ question: null, notice: null });

let resolveQuestion = null;
let timer = null;

/** The answer to the question on screen. */
export const answer = yes => {
  const resolve = resolveQuestion;
  resolveQuestion = null;
  messages.question = null;
  resolve?.(yes);
};

/**
 * Resolves to true or false. Options: `title`, `message`, `confirmText`,
 * `cancelText`, and `danger` for what cannot be undone.
 */
export const ask = question => {
  answer(false); // a second question closes the first
  return new Promise(resolve => {
    resolveQuestion = resolve;
    messages.question = question;
  });
};

export const dismiss = () => {
  clearTimeout(timer);
  messages.notice = null;
};

/** Good news leaves by itself; a failure stays until it is closed. */
export const tell = (text, tone = 'success') => {
  dismiss();
  messages.notice = { text, tone };
  if (tone !== 'danger') timer = setTimeout(dismiss, GOOD_NEWS_MS);
};
