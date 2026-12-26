export function LogoMark({ className = "size-7" }: { className?: string }) {
  return <img src="/cropwater-logo.webp" alt="" aria-hidden="true" className={`${className} rounded-lg object-contain`} />;
}
