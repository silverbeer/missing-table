<template>
  <!-- The signed-out landing page's hero (SB-2272, from App.vue). -->
  <div
    class="text-center mb-8 rounded-2xl py-14 px-6 text-white shadow-lg relative overflow-hidden"
    style="
      background-image: url('/hero-goal.png');
      background-size: cover;
      background-position: center;
    "
  >
    <div class="absolute inset-0 bg-brand-700/55 rounded-2xl"></div>
    <div class="relative z-10">
      <h1 class="text-3xl sm:text-4xl font-bold mb-3 tracking-tight">
        The table you've been missing.
      </h1>
      <p class="text-lg text-white/80 max-w-xl mx-auto">
        Community-built standings for the top youth soccer leagues in the US.
        Invite-only.
      </p>
      <div class="mt-7 flex flex-col sm:flex-row gap-3 justify-center">
        <button
          @click="$emit('request-invite')"
          class="dark bg-fg text-card px-8 py-3 rounded-lg font-semibold hover:bg-fg/90 transition-colors text-base shadow-xs"
        >
          Request Invite
        </button>
        <button
          @click="$emit('login')"
          class="bg-white/10 text-white px-8 py-3 rounded-lg font-semibold hover:bg-white/20 transition-colors text-base border border-white/40"
        >
          Login
        </button>
      </div>
    </div>
  </div>
</template>

<script setup>
defineEmits(['request-invite', 'login']);
</script>
