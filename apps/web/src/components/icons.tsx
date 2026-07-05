import type { SVGProps } from 'react';

/** Icônes inline 16×16, trait 1.5, currentColor — sobres et cohérentes. */

type IconProps = SVGProps<SVGSVGElement> & { size?: number };

function svgProps(size: number, props: Omit<IconProps, 'size'>) {
  return {
    width: size,
    height: size,
    viewBox: '0 0 16 16',
    fill: 'none',
    stroke: 'currentColor',
    strokeWidth: 1.5,
    strokeLinecap: 'round',
    strokeLinejoin: 'round',
    'aria-hidden': true,
    ...props,
  } as const;
}

export function ChatIcon({ size = 16, ...props }: IconProps) {
  return (
    <svg {...svgProps(size, props)}>
      <path d="M14 9.5A1.5 1.5 0 0 1 12.5 11H6.2L3 13.5V3.5A1.5 1.5 0 0 1 4.5 2h8A1.5 1.5 0 0 1 14 3.5Z" />
    </svg>
  );
}

export function LibraryIcon({ size = 16, ...props }: IconProps) {
  return (
    <svg {...svgProps(size, props)}>
      <path d="M8 3.5C7 2.6 5.6 2 4 2H2.5v10.5H4c1.6 0 3 .6 4 1.5 1-.9 2.4-1.5 4-1.5h1.5V2H12c-1.6 0-3 .6-4 1.5Z" />
      <path d="M8 3.5V14" />
    </svg>
  );
}

export function GraphIcon({ size = 16, ...props }: IconProps) {
  return (
    <svg {...svgProps(size, props)}>
      <circle cx="8" cy="3.5" r="1.8" />
      <circle cx="3.5" cy="12" r="1.8" />
      <circle cx="12.5" cy="12" r="1.8" />
      <path d="M7.2 5.2 4.3 10.4M8.8 5.2l2.9 5.2M5.3 12h5.4" />
    </svg>
  );
}

export function PlugIcon({ size = 16, ...props }: IconProps) {
  return (
    <svg {...svgProps(size, props)}>
      <path d="M6 2v3M10 2v3" />
      <path d="M4.5 5h7v2.5A3.5 3.5 0 0 1 8 11a3.5 3.5 0 0 1-3.5-3.5Z" />
      <path d="M8 11v3" />
    </svg>
  );
}

export function FolderIcon({ size = 16, ...props }: IconProps) {
  return (
    <svg {...svgProps(size, props)}>
      <path d="M2.5 4A1.5 1.5 0 0 1 4 2.5h2.4L8 4.2h4A1.5 1.5 0 0 1 13.5 5.7v5.8A1.5 1.5 0 0 1 12 13H4a1.5 1.5 0 0 1-1.5-1.5Z" />
    </svg>
  );
}

export function UsersIcon({ size = 16, ...props }: IconProps) {
  return (
    <svg {...svgProps(size, props)}>
      <circle cx="6" cy="5.5" r="2.5" />
      <path d="M2.5 13.5a3.5 3.5 0 0 1 7 0" />
      <path d="M10.5 3.3a2.5 2.5 0 0 1 0 4.4M13.5 13.5a3.5 3.5 0 0 0-2.6-3.4" />
    </svg>
  );
}

export function PlusIcon({ size = 16, ...props }: IconProps) {
  return (
    <svg {...svgProps(size, props)}>
      <path d="M8 3.5v9M3.5 8h9" />
    </svg>
  );
}

export function XIcon({ size = 16, ...props }: IconProps) {
  return (
    <svg {...svgProps(size, props)}>
      <path d="m4 4 8 8M12 4l-8 8" />
    </svg>
  );
}

export function DotsIcon({ size = 16, ...props }: IconProps) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 16 16"
      fill="currentColor"
      aria-hidden="true"
      {...props}
    >
      <circle cx="3.5" cy="8" r="1.3" />
      <circle cx="8" cy="8" r="1.3" />
      <circle cx="12.5" cy="8" r="1.3" />
    </svg>
  );
}

export function SunIcon({ size = 16, ...props }: IconProps) {
  return (
    <svg {...svgProps(size, props)}>
      <circle cx="8" cy="8" r="3" />
      <path d="M8 1.5V3M8 13v1.5M1.5 8H3M13 8h1.5M3.4 3.4l1.1 1.1M11.5 11.5l1.1 1.1M12.6 3.4l-1.1 1.1M4.5 11.5l-1.1 1.1" />
    </svg>
  );
}

export function MoonIcon({ size = 16, ...props }: IconProps) {
  return (
    <svg {...svgProps(size, props)}>
      <path d="M13.5 9.8A5.8 5.8 0 0 1 6.2 2.5a5.8 5.8 0 1 0 7.3 7.3Z" />
    </svg>
  );
}

export function ChevronsUpDownIcon({ size = 16, ...props }: IconProps) {
  return (
    <svg {...svgProps(size, props)}>
      <path d="m5 6 3-3 3 3M5 10l3 3 3-3" />
    </svg>
  );
}

export function ArrowLeftIcon({ size = 16, ...props }: IconProps) {
  return (
    <svg {...svgProps(size, props)}>
      <path d="M13 8H3M7 4 3 8l4 4" />
    </svg>
  );
}

export function UploadIcon({ size = 16, ...props }: IconProps) {
  return (
    <svg {...svgProps(size, props)}>
      <path d="M8 10V2.5M4.8 5.2 8 2l3.2 3.2" />
      <path d="M2.5 10.5v2A1.5 1.5 0 0 0 4 14h8a1.5 1.5 0 0 0 1.5-1.5v-2" />
    </svg>
  );
}

export function SearchIcon({ size = 16, ...props }: IconProps) {
  return (
    <svg {...svgProps(size, props)}>
      <circle cx="7" cy="7" r="4.5" />
      <path d="m13.5 13.5-3.3-3.3" />
    </svg>
  );
}

export function FileTextIcon({ size = 16, ...props }: IconProps) {
  return (
    <svg {...svgProps(size, props)}>
      <path d="M4 2h5l3.5 3.5V13A1 1 0 0 1 11.5 14h-7A1 1 0 0 1 3.5 13V3A1 1 0 0 1 4 2Z" />
      <path d="M9 2v3.5h3.5M6 8.5h4M6 11h4" />
    </svg>
  );
}

export function TableIcon({ size = 16, ...props }: IconProps) {
  return (
    <svg {...svgProps(size, props)}>
      <rect x="2.5" y="3" width="11" height="10" rx="1" />
      <path d="M2.5 6.5h11M6.5 6.5V13" />
    </svg>
  );
}

export function ImageIcon({ size = 16, ...props }: IconProps) {
  return (
    <svg {...svgProps(size, props)}>
      <rect x="2.5" y="3" width="11" height="10" rx="1.5" />
      <circle cx="6" cy="6.5" r="1.2" />
      <path d="m2.5 11 3-3 2.5 2.5L10.5 8l3 3" />
    </svg>
  );
}

export function WaveIcon({ size = 16, ...props }: IconProps) {
  return (
    <svg {...svgProps(size, props)}>
      <path d="M2.5 6.5v3M5.25 4.5v7M8 2.5v11M10.75 4.5v7M13.5 6.5v3" />
    </svg>
  );
}

export function FilmIcon({ size = 16, ...props }: IconProps) {
  return (
    <svg {...svgProps(size, props)}>
      <rect x="2.5" y="3" width="11" height="10" rx="1.5" />
      <path d="m6.8 6 3.2 2-3.2 2Z" />
    </svg>
  );
}

export function CodeIcon({ size = 16, ...props }: IconProps) {
  return (
    <svg {...svgProps(size, props)}>
      <path d="m5.5 5-3 3 3 3M10.5 5l3 3-3 3" />
    </svg>
  );
}

export function GitIcon({ size = 16, ...props }: IconProps) {
  return (
    <svg {...svgProps(size, props)}>
      <circle cx="4" cy="4" r="1.6" />
      <circle cx="4" cy="12" r="1.6" />
      <circle cx="11.5" cy="8" r="1.6" />
      <path d="M4 5.6v4.8M5.4 5.4A3.5 3.5 0 0 0 9.9 8" />
    </svg>
  );
}

export function CloudIcon({ size = 16, ...props }: IconProps) {
  return (
    <svg {...svgProps(size, props)}>
      <path d="M5 12.5a3 3 0 0 1-.4-5.97A3.5 3.5 0 0 1 11 6.5a2.75 2.75 0 0 1 .5 5.45.9.9 0 0 1-.2.05Z" />
    </svg>
  );
}

export function ChevronDownIcon({ size = 16, ...props }: IconProps) {
  return (
    <svg {...svgProps(size, props)}>
      <path d="m4 6 4 4 4-4" />
    </svg>
  );
}

export function RefreshIcon({ size = 16, ...props }: IconProps) {
  return (
    <svg {...svgProps(size, props)}>
      <path d="M13 8a5 5 0 1 1-1.46-3.54" />
      <path d="M13.5 2.5V5H11" />
    </svg>
  );
}

export function PauseIcon({ size = 16, ...props }: IconProps) {
  return (
    <svg {...svgProps(size, props)}>
      <path d="M5.5 3v10M10.5 3v10" />
    </svg>
  );
}

export function PlayIcon({ size = 16, ...props }: IconProps) {
  return (
    <svg {...svgProps(size, props)}>
      <path d="M4.5 3.2v9.6l8-4.8Z" />
    </svg>
  );
}

export function ExternalLinkIcon({ size = 16, ...props }: IconProps) {
  return (
    <svg {...svgProps(size, props)}>
      <path d="M9 3h4v4M13 3 7.5 8.5" />
      <path d="M11 9.5V12a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1V6a1 1 0 0 1 1-1h2.5" />
    </svg>
  );
}

export function GlobeIcon({ size = 16, ...props }: IconProps) {
  return (
    <svg {...svgProps(size, props)}>
      <circle cx="8" cy="8" r="6" />
      <path d="M2 8h12M8 2c1.8 1.6 2.8 3.8 2.8 6S9.8 12.4 8 14c-1.8-1.6-2.8-3.8-2.8-6S6.2 3.6 8 2Z" />
    </svg>
  );
}

export function PanelRightIcon({ size = 16, ...props }: IconProps) {
  return (
    <svg {...svgProps(size, props)}>
      <rect x="2.5" y="3" width="11" height="10" rx="1.5" />
      <path d="M10 3v10" />
    </svg>
  );
}

export function SettingsIcon({ size = 16, ...props }: IconProps) {
  return (
    <svg {...svgProps(size, props)}>
      <circle cx="8" cy="8" r="2" />
      <path d="M8 1.5v1.7M8 12.8v1.7M2.6 4.9l1.5.85M11.9 10.25l1.5.85M2.6 11.1l1.5-.85M11.9 5.75l1.5-.85" />
    </svg>
  );
}

export function CheckIcon({ size = 16, ...props }: IconProps) {
  return (
    <svg {...svgProps(size, props)}>
      <path d="m3.5 8.5 3 3 6-7" />
    </svg>
  );
}

export function PencilIcon({ size = 16, ...props }: IconProps) {
  return (
    <svg {...svgProps(size, props)}>
      <path d="M11 2.5 13.5 5 5.5 13H3v-2.5Z" />
      <path d="M9.5 4 12 6.5" />
    </svg>
  );
}

export function SwordsIcon({ size = 16, ...props }: IconProps) {
  return (
    <svg {...svgProps(size, props)}>
      <path d="M13.5 2.5 8 8m0 0-1.5-1.5M8 8l1.5 1.5M2.5 2.5 8 8" />
      <path d="M2 11.5 4.5 14M11.5 11.5 14 14M4.5 11.5 2 14M11.5 11.5 9 14" />
    </svg>
  );
}

export function TrashIcon({ size = 16, ...props }: IconProps) {
  return (
    <svg {...svgProps(size, props)}>
      <path d="M3 4.5h10M6.5 4.5V3h3v1.5M4.5 4.5l.5 8a1 1 0 0 0 1 1h4a1 1 0 0 0 1-1l.5-8" />
    </svg>
  );
}

/** Jauge / tableau de bord (006-admin-packaging) : demi-cadran avec aiguille. */
export function GaugeIcon({ size = 16, ...props }: IconProps) {
  return (
    <svg {...svgProps(size, props)}>
      <path d="M2.5 11.5a5.5 5.5 0 1 1 11 0" />
      <path d="M8 11.5 10.5 6.5" />
    </svg>
  );
}
