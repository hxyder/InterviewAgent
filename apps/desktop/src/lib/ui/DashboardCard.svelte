<script lang="ts">
  export let title = "";
  export let eyebrow = "";
  export let className = "";
  export let compact = false;
</script>

<section class={`dashboard-card ${className}`} class:compact>
  {#if title || eyebrow}
    <header class="dashboard-card__header">
      <div>
        {#if eyebrow}
          <span>{eyebrow}</span>
        {/if}
        {#if title}
          <h3>{title}</h3>
        {/if}
      </div>
      <slot name="actions" />
    </header>
  {/if}
  <slot />
</section>

<style>
  .dashboard-card {
    min-width: 0;
    display: grid;
    align-content: start;
    gap: 12px;
    border: 1px solid var(--st-border, rgba(214, 222, 235, .95));
    border-radius: var(--st-radius-md, 12px);
    padding: 15px;
    background: var(--st-surface, rgba(255, 255, 255, .94));
    box-shadow: var(--st-shadow-card, 0 4px 12px rgba(15, 23, 42, .035));
  }

  .dashboard-card.compact {
    padding: 13px;
  }

  .dashboard-card__header {
    display: flex;
    align-items: flex-start;
    justify-content: space-between;
    gap: 12px;
    margin-bottom: 0;
  }

  .dashboard-card__header div {
    display: grid;
    gap: 4px;
    min-width: 0;
  }

  .dashboard-card__header h3 {
    margin: 0;
    color: var(--st-ink, #101828);
    font-size: .94rem;
    font-weight: 650;
    line-height: 1.25;
    letter-spacing: 0;
  }

  .dashboard-card__header span {
    color: color-mix(in srgb, var(--st-primary, #4648d4) 72%, var(--st-muted, #5f6070));
    font-size: .7rem;
    font-weight: 650;
    letter-spacing: .02em;
    text-transform: uppercase;
  }
</style>
