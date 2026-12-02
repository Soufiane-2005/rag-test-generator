interface CodeEditorProps {
  value: string;
  onChange: (value: string) => void;
  placeholder?: string;
  label: string;
  rows?: number;
  readOnly?: boolean;
  className?: string;
}

export function CodeEditor({
  value,
  onChange,
  placeholder,
  label,
  rows = 18,
  readOnly = false,
  className = "",
}: CodeEditorProps) {
  return (
    <label className={`editor-wrap ${className}`}>
      <span className="sr-only">{label}</span>
      <textarea
        className="code-editor"
        value={value}
        onChange={(event) => onChange(event.target.value)}
        placeholder={placeholder}
        rows={rows}
        readOnly={readOnly}
        spellCheck={false}
        autoCapitalize="off"
        autoComplete="off"
        autoCorrect="off"
        aria-label={label}
      />
    </label>
  );
}
