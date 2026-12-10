// Battle target pickers: a popover with one row per target (its icons, then its name). The editor's picker picks one
// (a "General purpose" row first); the list filter's picker toggles any number ("All targets" first and clears them).
// Both only report the choice; the parent closes (unmounts) a single picker, the multi picker stays open until closed.

import type { Lang } from './i18n.ts'
import { TargetIcons } from './common.tsx'
import type { T } from './i18n/t.ts'
import { closePopoverOf, Popover } from './Popover.tsx'
import { targetLabel } from './targets.ts'
import type { Target } from './types.ts'

const rowLabel = (tg: Target, lang: Lang, t: T) => (tg.retired ? t('targetRetiredOption', { name: targetLabel(tg, lang) }) : targetLabel(tg, lang))

function Head({ title, t }: { title: string; t: T }) {
  return (
    <header class="cms-lah-pop-head">
      <h2 class="cms-lah-dialog-title">{title}</h2>
      <button type="button" class="cms-lah-btn cms-lah-btn-icon" aria-label={t('close')} title={t('close')} onClick={(e) => closePopoverOf(e.currentTarget)}>
        <span aria-hidden="true">×</span>
      </button>
    </header>
  )
}

/** The leading row ("General purpose" / "All targets"): no icons, a dashed placeholder to keep the names aligned. */
function NoneRow({ label, pressed, onClick }: { label: string; pressed: boolean; onClick(): void }) {
  return (
    <li>
      <button type="button" class="cms-lah-target-item" aria-pressed={pressed} onClick={onClick}>
        <span class="cms-lah-target-icons" aria-hidden="true">
          <span class="cms-lah-icon cms-lah-icon-md cms-lah-icon-empty">∅</span>
        </span>
        <span class="cms-lah-target-name">{label}</span>
      </button>
    </li>
  )
}

interface CommonProps {
  /** The targets to offer, in order (the caller decides about the retired ones). */
  targets: readonly Target[]
  title: string
  lang: Lang
  t: T
  onClose(): void
}

interface SingleProps extends CommonProps {
  selectedId: string | null
  /** Label of the first row, which reports null. */
  noneLabel: string
  /** Optional line under the title. */
  hint?: string
  onSelect(id: string | null): void
}

export function TargetPickerPopover({ targets, selectedId, noneLabel, title, hint, lang, t, onSelect, onClose }: SingleProps) {
  return (
    <Popover label={title} onClose={onClose}>
      <Head title={title} t={t} />
      {hint && <p class="cms-lah-muted cms-lah-small cms-lah-target-hint">{hint}</p>}
      <ul class="cms-lah-target-list">
        <NoneRow label={noneLabel} pressed={selectedId === null} onClick={() => onSelect(null)} />
        {targets.map((tg) => (
          <li key={tg.id}>
            <button type="button" class="cms-lah-target-item" aria-pressed={tg.id === selectedId} onClick={() => onSelect(tg.id)}>
              <TargetIcons target={tg} size="md" reserve />
              <span class="cms-lah-target-name">{rowLabel(tg, lang, t)}</span>
            </button>
          </li>
        ))}
      </ul>
    </Popover>
  )
}

interface MultiProps extends CommonProps {
  selectedIds: readonly string[]
  /** Label of the first row, which is pressed while nothing is selected and clears the selection. */
  allLabel: string
  onToggle(id: string): void
  onClear(): void
}

export function TargetMultiPickerPopover({ targets, selectedIds, allLabel, title, lang, t, onToggle, onClear, onClose }: MultiProps) {
  return (
    <Popover label={title} onClose={onClose}>
      <Head title={title} t={t} />
      <ul class="cms-lah-target-list">
        <NoneRow label={allLabel} pressed={selectedIds.length === 0} onClick={onClear} />
        {targets.map((tg) => (
          <li key={tg.id}>
            <button type="button" class="cms-lah-target-item" aria-pressed={selectedIds.includes(tg.id)} onClick={() => onToggle(tg.id)}>
              <TargetIcons target={tg} size="md" reserve />
              <span class="cms-lah-target-name">{rowLabel(tg, lang, t)}</span>
            </button>
          </li>
        ))}
      </ul>
    </Popover>
  )
}
