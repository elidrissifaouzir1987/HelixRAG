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
