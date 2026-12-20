import html2canvas from 'html2canvas';
import { ref } from 'vue';
import {
  paintedBackground,
  plainColours,
  withHtml2canvasBaselineFix,
} from '../utils/igCapture';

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
      const canvas = await withHtml2canvasBaselineFix(() =>
        html2canvas(target.value, {
          backgroundColor: paintedBackground(target.value),
          scale: 2, // Higher resolution
          logging: false,
          useCORS: true, // Enable CORS for cross-origin images (logos)
          allowTaint: false, // Don't taint canvas (safer)
          onclone: (_doc, clonedEl) => plainColours(clonedEl),
        })
      );
      canvas.toBlob(async blob => {
        try {
          await navigator.clipboard.write([
            new ClipboardItem({ 'image/png': blob }),
          ]);
          finish('success');
        } catch (err) {
          console.error('Failed to copy to clipboard:', err);
          finish('error');
        }
      }, 'image/png');
    } catch (err) {
      console.error('Failed to capture scoreboard:', err);
      finish('error');
    }
  };

  return { shareStatus, shareScoreboard };
}
