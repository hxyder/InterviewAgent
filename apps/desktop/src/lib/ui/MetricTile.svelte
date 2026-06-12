<script lang="ts">
  export let label = "";
  export let value: string | number = "";
  export let meta = "";
  export let tone: "blue" | "violet" | "cyan" | "green" | "amber" | "rose" = "blue";
  export let dense = false;
</script>

<article class={`metric-tile tone-${tone}`} class:dense>
  <span>{label}</span>
  <strong title={String(value)}>{value}</strong>
  {#if meta}
    <small>{meta}</small>
  {/if}
</article>

<style>
  .metric-tile {
    --tone: var(--st-blue, #3d7bfd);
    --tone-bg: var(--st-blue-soft, #eff6ff);
    position: relative;
    overflow: hidden;
    display: grid;
    gap: 4px;
    min-width: 0;
    min-height: 50px;
    border: 1px solid var(--st-border, rgba(222, 228, 240, .95));
    border-radius: var(--st-radius-md, 12px);
    padding: 9px 12px 9px 14px;
    background: var(--st-surface, #ffffff);
    box-shadow: var(--st-shadow-card, 0 4px 12px rgba(15, 23, 42, .03));
  }

  .metric-tile::after {
    content: "";
    position: absolute;
    inset: 0 auto 0 0;
    width: 2px;
    background: color-mix(in srgb, var(--tone) 58%, transparent);
  }

  .metric-tile.dense {
    min-height: 50px;
    padding: 9px 12px 9px 14px;
  }

  .metric-tile span,
  .metric-tile small {
    overflow: hidden;
    color: color-mix(in srgb, var(--tone) 72%, #586174);
    font-size: .68rem;
    font-weight: 650;
    text-overflow: ellipsis;
    text-transform: uppercase;
    white-space: nowrap;
  }

  .metric-tile strong {
    overflow: hidden;
    color: var(--st-ink, #101828);
    font-size: .9rem;
    font-weight: 650;
    line-height: 1.15;
    text-overflow: ellipsis;
    white-space: nowrap;
  }

  .metric-tile small {
    color: #667085;
    font-size: .72rem;
    font-weight: 680;
    text-transform: none;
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
