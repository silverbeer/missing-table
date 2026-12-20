import { ref } from 'vue';
import { captureBlob } from '../utils/captureImage';
import { paintedBackground } from '../utils/igCapture';

/**
 * Copies a part of the page to the clipboard as a picture (SB-2109).
 * `shareStatus` is null, 'copying', 'success' or 'error'; the last two clear
 * themselves.
 */
export function useCopyScoreboard(target) {
  const shareStatus = ref(null);

  const finish = status => {
    shareStatus.value = status;
    setTimeout(() => {
      shareStatus.value = null;
    }, 2000);
  };

  const shareScoreboard = async () => {
    if (!target.value) return;
    shareStatus.value = 'copying';
    try {
      const blob = await captureBlob(target.value, {
        backgroundColor: paintedBackground(target.value),
        scale: 2, // Higher resolution
      });
      try {
        await navigator.clipboard.write([
          new ClipboardItem({ 'image/png': blob }),
        ]);
        finish('success');
      } catch (err) {
        console.error('Failed to copy to clipboard:', err);
        finish('error');
      }
    } catch (err) {
      console.error('Failed to capture scoreboard:', err);
      finish('error');
    }
  };

  return { shareStatus, shareScoreboard };
}
