interface SpinnerProps {
  large?: boolean;
  label?: string;
}

export function Spinner({ large = false, label = "Loading" }: SpinnerProps) {
  return (
    <span
      className={large ? "spinner spinner-large" : "spinner"}
      role="status"
      aria-label={label}
    />
  );
}
