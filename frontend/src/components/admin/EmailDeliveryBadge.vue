<template>
  <StatusBadge v-if="delivery" :tone="delivery.tone" :title="delivery.title">{{
    delivery.label
  }}</StatusBadge>
</template>

<script setup>
import { computed } from 'vue';
import StatusBadge from '@/components/ui/StatusBadge.vue';
import { emailDelivery } from '@/utils/emailDelivery';

/** Whether an email arrived. Draws nothing for one nobody tracked. */
const props = defineProps({
  // Anything with an email_status: an invite, or a reply from the inbox.
  row: { type: Object, required: true },
});
const delivery = computed(() => emailDelivery(props.row));
</script>
