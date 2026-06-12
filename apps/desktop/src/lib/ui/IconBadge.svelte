<script lang="ts">
  export let icon = "";
  export let label = "";
  export let tone: "blue" | "violet" | "cyan" | "green" | "amber" | "rose" = "violet";
</script>

<span class={`icon-badge tone-${tone}`} aria-label={label} title={label}>
  {icon || label.slice(0, 1)}
</span>

<style>
  .icon-badge {
    --tone: var(--st-primary, #5b5cf6);
    --tone-bg: var(--st-primary-soft, #eef2ff);
    display: grid;
    place-items: center;
    width: 30px;
    height: 30px;
    min-width: 30px;
    border: 1px solid color-mix(in srgb, var(--tone) 16%, #ffffff);
    border-radius: 8px;
    color: var(--tone);
    background: var(--tone-bg);
    font-size: .7rem;
    font-weight: 650;
    line-height: 1;
  }

  .tone-blue {
    --tone: var(--st-blue, #3d7bfd);
    --tone-bg: var(--st-blue-soft, #eff6ff);
  }

  .tone-violet {
    --tone: var(--st-primary, #5b5cf6);
    --tone-bg: var(--st-primary-soft, #f4f3ff);
  }

  .tone-cyan {
    --tone: var(--st-teal, #0891b2);
    --tone-bg: var(--st-teal-soft, #ecfeff);
  }

  .tone-green {
    --tone: var(--st-success, #0f9f8f);
    --tone-bg: var(--st-success-soft, #ecfdf5);
  }

  .tone-amber {
    --tone: var(--st-warning, #d97706);
    --tone-bg: var(--st-warning-soft, #fffbeb);
  }

  .tone-rose {
    --tone: var(--st-danger, #e11d48);
    --tone-bg: var(--st-danger-soft, #fff1f2);
  }
</style>
