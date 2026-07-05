import type { ComponentType } from 'react';
import type { DocType } from '../lib/types';
import {
  CodeIcon,
  FileTextIcon,
  FilmIcon,
  ImageIcon,
  TableIcon,
  WaveIcon,
} from './icons';

const iconByType: Record<DocType, ComponentType<{ size?: number; className?: string }>> = {
  pdf: FileTextIcon,
  office: TableIcon,
  text: FileTextIcon,
  image: ImageIcon,
  audio: WaveIcon,
  video: FilmIcon,
  code: CodeIcon,
};

/** Pastille icône par type de document, aux couleurs accent du thème. */
export function DocTypeIcon({ docType, size = 16 }: { docType: DocType; size?: number }) {
  const Icon = iconByType[docType] ?? FileTextIcon;
  return (
    <div
      aria-hidden="true"
      className="flex size-9 shrink-0 items-center justify-center rounded-md bg-accent-soft text-accent"
    >
      <Icon size={size} />
    </div>
  );
}
