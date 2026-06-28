import BrainCircuit from "lucide-react/dist/esm/icons/brain-circuit";

type Props = {
  active: boolean;
  label: string;
};

export function ThinkingIndicator({ active, label }: Props) {
  return (
    <div className={active ? "thinking-indicator is-active" : "thinking-indicator"} aria-live="polite">
      <span className="thinking-icon-wrap" aria-hidden="true">
        <BrainCircuit size={16} />
      </span>
      <span>{active ? label : "等待输入"}</span>
    </div>
  );
}
