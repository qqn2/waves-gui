import { useEffect, useState } from 'react';
import { MoreHorizontal } from 'lucide-react';
import type { Signal } from '../shared/types';
import { useStore } from '../shared/store';
import { OverflowText } from '../shared/OverflowText';
import { DragHandle } from './DragHandle';
import { InlineEditor } from './InlineEditor';
import styles from './SignalPanel.module.css';
import { runAfterSourceFlush } from '../codePanel/sourceMutationGuard';

export interface SignalRowProps {
  signal: Signal;
  zoom: number;
  /** Label's share of the shared renderer row, in logical pixels. */
  displayHeight?: number;
  depth: number;
  selected: boolean;
  dropHighlight: boolean;
  forceEdit?: boolean;
  onEditEnd?: () => void;
  onDragStart: (e: React.DragEvent, id: string) => void;
  onDragEnd: () => void;
  onDragOver: (e: React.DragEvent, id: string) => void;
  onDrop: (e: React.DragEvent, id: string) => void;
  onOpenMenu: (signal: Signal, anchor: { x: number; y: number }) => void;
  onSelect?: (id: string) => void;
}

function typeBadge(type: Signal['type']): string {
  if (type === 'vector') return 'BUS';
  if (type === 'analogue') return 'ANA';
  if (type === 'spacer') return '—';
  return 'BIT';
}

export function SignalRow({
  signal,
  zoom,
  displayHeight,
  depth,
  selected,
  dropHighlight,
  forceEdit = false,
  onEditEnd,
  onDragStart,
  onDragEnd,
  onDragOver,
  onDrop,
  onOpenMenu,
  onSelect,
}: SignalRowProps) {
  const renameSignal = useStore((s) => s.renameSignal);
  const [editing, setEditing] = useState(false);

  useEffect(() => {
    if (forceEdit) setEditing(true);
  }, [forceEdit]);

  const h = (displayHeight ?? signal.rowHeight) * zoom;
  const rowClass = [
    styles.row,
    selected ? styles.rowSelected : '',
    dropHighlight ? styles.rowDropTarget : '',
  ]
    .filter(Boolean)
    .join(' ');

  const openMenuAt = (clientX: number, clientY: number) => {
    onOpenMenu(signal, { x: clientX, y: clientY });
  };

  return (
    <div
      className={rowClass}
      data-signal-row="true"
      data-signal-id={signal.id}
      style={{ height: h, paddingLeft: 8 + depth * 12 }}
      onDragOver={(e) => onDragOver(e, signal.id)}
      onDrop={(e) => onDrop(e, signal.id)}
      onContextMenu={(e) => {
        e.preventDefault();
        openMenuAt(e.clientX, e.clientY);
      }}
      onClick={() => onSelect?.(signal.id)}
    >
      <DragHandle
        onDragStart={(e) => onDragStart(e, signal.id)}
        onDragEnd={onDragEnd}
      />
      <span className={styles.badge}>{typeBadge(signal.type)}</span>
      {editing ? (
        <InlineEditor
          value={signal.name}
          onCommit={(name) => {
            runAfterSourceFlush(() => renameSignal(signal.id, name));
            setEditing(false);
            onEditEnd?.();
          }}
          onCancel={() => {
            setEditing(false);
            onEditEnd?.();
          }}
        />
      ) : (
        <OverflowText
          className={styles.name}
          text={signal.name}
          emptyText="(unnamed)"
          onDoubleClick={() => setEditing(true)}
        />
      )}
      <button
        type="button"
        className={styles.menuBtn}
        aria-label="Signal actions"
        onClick={(e) => {
          const rect = e.currentTarget.getBoundingClientRect();
          openMenuAt(rect.left, rect.bottom);
        }}
      >
        <MoreHorizontal size={16} />
      </button>
    </div>
  );
}
