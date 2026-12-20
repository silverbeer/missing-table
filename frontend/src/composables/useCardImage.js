/**
 * An Instagram card as a PNG: drawn at full size, then copied, downloaded or
 * shared (SB-2255). One copy of the Safari rules for every share dialog.
 *
 * Phones get the share sheet ("Save Image", Instagram) rather than a download
 * that an iPhone files away in the Files app (SB-1923).
 */
import { computed, ref, shallowRef, watch } from 'vue';
import html2canvas from 'html2canvas';
import { plainColours, withHtml2canvasBaselineFix } from '@/utils/igCapture';
import { downloadBlob, prefersShareSheet, shareFile } from '@/utils/saveImage';

// html2canvas reads computed styles as it draws: a font still loading leaves
// the preview right and the PNG set in a fallback face.
const loadFonts = async fonts => {
  if (!document.fonts) return;
  try {
    for (const font of fonts) await document.fonts.load(font);
    await document.fonts.ready;
  } catch {
    // A font that fails to load still leaves a card.
  }
};

/**
 * - `element()`: the full-size card, offscreen
 * - `size()`: { width, height }
 * - `background()`, `fonts()`, `fileName()`
 * - `onclone(el)`: last changes to the copy that is drawn
 * - `before()`: runs ahead of every copy and save, such as storing the photo
 * - `drawnFrom()`: what the card shows; a change makes a held card stale
 */
export function useCardImage({
  element,
  size,
  background,
  fonts,
  fileName,
  onclone,
  before,
  drawnFrom,
}) {
  const status = ref(null); // 'saving' | 'copying' | 'copied'
  const error = ref('');
  // Safari refuses a share that outlasts the tap: the card waits for another.
  const held = shallowRef(null);
  const busy = computed(() => ['saving', 'copying'].includes(status.value));
  const useShareSheet = prefersShareSheet();

  const draw = async () => {
    const el = element();
    if (!el) throw new Error('Capture card not mounted');
    await loadFonts(fonts());
    const { width, height } = size();
    const canvas = await withHtml2canvasBaselineFix(() =>
      html2canvas(el, {
        backgroundColor: background(),
        scale: 1, // Already full size.
        useCORS: true,
        allowTaint: false,
        logging: false,
        width,
        height,
        windowWidth: width,
        windowHeight: height,
        onclone: async (_doc, clonedEl) => {
          plainColours(clonedEl);
          await onclone?.(clonedEl);
        },
      })
    );
    return new Promise(resolve => canvas.toBlob(resolve, 'image/png'));
  };
  const prepare = async () => {
    await before?.();
    return draw();
  };

  const copy = async () => {
    if (busy.value) return;
    error.value = '';
    status.value = 'copying';
    try {
      // write() runs inside the tap with the PNG still to come: Safari refuses
      // a write made after the card has been drawn. Chrome takes it too.
      const png = prepare();
      // If the write itself is refused, the drawing is never awaited.
      png.catch(() => {});
      await navigator.clipboard.write([
        new ClipboardItem({ 'image/png': png }),
      ]);
      status.value = 'copied';
      setTimeout(() => {
        if (status.value === 'copied') status.value = null;
      }, 2000);
    } catch (err) {
      console.error('Failed to copy share card:', err);
      status.value = null;
      error.value = useShareSheet
        ? 'Failed to copy to clipboard. Try Save image instead.'
        : 'Failed to copy to clipboard. Try Download PNG instead.';
    }
  };

  const shareOrHold = async file => {
    const outcome = await shareFile(file);
    held.value = outcome === 'needs-tap' ? file : null;
  };

  const save = async () => {
    if (busy.value) return;
    error.value = '';
    // Second tap: share the card already drawn, inside this tap.
    if (held.value) {
      try {
        await shareOrHold(held.value);
      } catch (err) {
        console.error('Failed to share card:', err);
        held.value = null;
        error.value = "Couldn't open sharing. Try again.";
      }
      return;
    }
    status.value = 'saving';
    try {
      const blob = await prepare();
      const name = fileName();
      if (useShareSheet) {
        try {
          await shareOrHold(new File([blob], name, { type: 'image/png' }));
        } catch (err) {
          // The share sheet failed outright: fall back to a download.
          console.error('Share sheet failed, downloading instead:', err);
          downloadBlob(blob, name);
        }
      } else {
        downloadBlob(blob, name);
      }
    } catch (err) {
      console.error('Failed to generate share card:', err);
      error.value = 'Failed to generate the share card. Try again.';
    } finally {
      status.value = null;
    }
  };

  const drop = () => {
    held.value = null;
  };
  watch(drawnFrom, drop);

  const copyText = computed(
    () =>
      ({ copying: 'Copying…', copied: 'Copied!' })[status.value] ??
      'Copy to clipboard'
  );
  const saveText = computed(() => {
    if (status.value === 'saving') return 'Generating…';
    if (held.value) return 'Ready — tap to save';
    return useShareSheet ? 'Save image' : 'Download PNG';
  });

  return { busy, error, copyText, saveText, draw, copy, save, drop };
}
