type BrandLogoProps = {
  inverse?: boolean;
  iconOnly?: boolean;
};

export function BrandLogo({
  inverse = false,
  iconOnly = false,
}: BrandLogoProps) {
  return (
    <span
      className={`ks-logo${inverse ? " ks-logo--inverse" : ""}`}
      role="img"
      aria-label="KnowSphere"
    >
      <svg
        className="ks-logo__mark"
        viewBox="0 0 64 64"
        fill="none"
        aria-hidden="true"
      >
        <path
          d="M52 16A27 27 0 1 0 55 44"
          stroke="currentColor"
          strokeWidth="3"
          strokeLinecap="round"
        />

        <path
          d="M19 25 47 14 42 39 19 25 37 52 42 39"
          stroke="#8070B5"
          strokeWidth="1.2"
          strokeLinejoin="round"
        />

        <circle cx="19" cy="25" r="4" fill="#8070B5" />
        <circle cx="47" cy="14" r="4" fill="currentColor" />
        <circle cx="42" cy="39" r="4" fill="#8070B5" />
        <circle cx="37" cy="52" r="3.5" fill="#AFA1E7" />
      </svg>

      {!iconOnly && (
        <span className="ks-logo__wordmark">KnowSphere</span>
      )}
    </span>
  );
}