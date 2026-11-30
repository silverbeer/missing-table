<template>
  <div
    v-if="hasLogo || showInitials"
    :class="containerClass"
    :style="containerStyle"
  >
    <!-- Logo image (sized variant with fallback to base) -->
    <img
      v-if="hasLogo"
      :src="activeSrc"
      :alt="`${name} logo`"
      :class="imgClass"
      @error="onImgError"
    />
    <!-- Initials fallback for md/lg/xl when no logo -->
    <span v-else-if="showInitials" :class="initialsClass">
      {{ initial }}
    </span>
  </div>
</template>

<script setup>
import { computed, ref } from 'vue';

const props = defineProps({
  logoUrl: {
    type: String,
    default: '',
  },
  name: {
    type: String,
    default: '',
  },
  size: {
    type: String,
    default: 'sm',
    validator: v => ['xs', 'sm', 'md', 'lg', 'xl'].includes(v),
  },
});

const imgFailed = ref(false);
const variantFailed = ref(false);

const sizeSuffix = computed(() => {
  if (['xs', 'sm'].includes(props.size)) return '_sm';
  if (['md', 'lg'].includes(props.size)) return '_md';
  return ''; // xl uses base
});

const sizedLogoUrl = computed(() => {
  if (!props.logoUrl || !sizeSuffix.value) return props.logoUrl;
  // Keep any query: stored URLs end in `.png?` or `.png?v=…` (SB-1898).
  return props.logoUrl.replace(
    /\.png(\?[^#]*)?$/,
    (_, query = '') => `${sizeSuffix.value}.png${query}`
  );
});

const activeSrc = computed(() => {
  if (variantFailed.value || !sizeSuffix.value) return props.logoUrl;
  return sizedLogoUrl.value;
});

const onImgError = () => {
  // If the sized variant failed, fall back to base URL
  if (!variantFailed.value && sizeSuffix.value) {
    variantFailed.value = true;
    return;
  }
  // Base URL also failed — no logo available
  imgFailed.value = true;
};

const hasLogo = computed(() => props.logoUrl && !imgFailed.value);

const initial = computed(() => {
  return props.name ? props.name.charAt(0).toUpperCase() : '?';
});

// Only show initials fallback at md/lg/xl sizes
const showInitials = computed(() => {
  return !hasLogo.value && ['md', 'lg', 'xl'].includes(props.size);
});

const sizeConfig = computed(() => {
  const sizes = {
    xs: { container: 'w-6 h-6', img: 'w-5 h-5', text: 'text-[10px]' },
    sm: { container: 'w-8 h-8', img: 'w-7 h-7', text: 'text-xs' },
    md: { container: 'w-10 h-10', img: 'w-9 h-9', text: 'text-sm' },
    lg: { container: 'w-14 h-14', img: 'w-12 h-12', text: 'text-lg' },
    xl: {
      container: 'w-[140px] h-[140px]',
      img: 'w-[120px] h-[120px]',
      text: 'text-4xl',
    },
  };
  return sizes[props.size];
});

const containerClass = computed(() => {
  const base =
    'rounded-full flex items-center justify-center overflow-hidden flex-shrink-0';
  return `${base} ${sizeConfig.value.container}`;
});

const containerStyle = computed(() => {
  // Only add background for visible content (logo or initials)
  if (hasLogo.value || showInitials.value) {
    return { backgroundColor: 'rgba(255, 255, 255, 0.1)' };
  }
  return {};
});

const imgClass = computed(() => {
  return `${sizeConfig.value.img} object-contain`;
});

const initialsClass = computed(() => {
  return `${sizeConfig.value.text} font-bold text-fg-muted`;
});
</script>
