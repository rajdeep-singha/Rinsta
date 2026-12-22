import { useRef, useState, type FormEvent } from "react";

type TopBarProps = {
  busy: boolean;
  onLink: (url: string) => void;
  onFile: (file: File) => void;
};

export default function TopBar({ busy, onLink, onFile }: TopBarProps) {
  const fileRef = useRef<HTMLInputElement>(null);
  const [url, setUrl] = useState("");

  function submit(event: FormEvent) {
    event.preventDefault();
    if (!url.trim()) return;
    onLink(url.trim());
    setUrl("");
  }

  return (
    <header className="topbar">
      <div className="brand">
        <a href="/">
          <strong>Cricreel</strong>
        </a>
        <span>Clip desk</span>
      </div>
      <form className="link-form" onSubmit={submit}>
        <input
          value={url}
          onChange={(event) => setUrl(event.target.value)}
          placeholder="Paste a YouTube link"
          aria-label="YouTube link"
        />
        <button type="submit" className="secondary" disabled={!url.trim() || busy}>
          Open link
        </button>
      </form>
      <button type="button" onClick={() => fileRef.current?.click()} disabled={busy}>
        Upload video
      </button>
      <input
        ref={fileRef}
        type="file"
        accept="video/*"
        hidden
        onChange={(event) => {
          const file = event.target.files?.[0];
          if (file) onFile(file);
          event.target.value = "";
        }}
      />
    </header>
  );
}
