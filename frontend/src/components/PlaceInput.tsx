import { useEffect, useId, useRef, useState } from "react";
import { searchPlaces } from "../api/client";
import type { Place, PlaceInputValue } from "../api/types";

interface Props {
  label: string;
  value: PlaceInputValue;
  onChange: (value: PlaceInputValue) => void;
  placeholder?: string;
}

/** Text input with debounced place suggestions. Typing clears the picked coordinates. */
export function PlaceInput({ label, value, onChange, placeholder }: Props) {
  const id = useId();
  const [results, setResults] = useState<Place[]>([]);
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(-1);
  const picked = value.lat != null;
  const blurTimer = useRef<number>(undefined);

  useEffect(() => {
    const q = value.label.trim();
    if (picked || q.length < 3) {
      setResults([]);
      return;
    }
    const ctrl = new AbortController();
    const t = window.setTimeout(() => {
      searchPlaces(q, ctrl.signal)
        .then((r) => {
          setResults(r.results);
          setActive(-1);
        })
        .catch(() => setResults([]));
    }, 300);
    return () => {
      ctrl.abort();
      window.clearTimeout(t);
    };
  }, [value.label, picked]);

  const choose = (p: Place) => {
    onChange({ label: p.label, lat: p.lat, lon: p.lon });
    setOpen(false);
  };

  const onKeyDown = (e: React.KeyboardEvent) => {
    if (!open || !results.length) return;
    if (e.key === "ArrowDown") {
      e.preventDefault();
      setActive((a) => (a + 1) % results.length);
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      setActive((a) => (a <= 0 ? results.length - 1 : a - 1));
    } else if (e.key === "Enter" && active >= 0) {
      e.preventDefault();
      choose(results[active]);
    } else if (e.key === "Escape") {
      setOpen(false);
    }
  };

  return (
    <div className="field place-input">
      <label htmlFor={id}>{label}</label>
      <div className="place-input__box">
        <span className={`place-input__dot ${picked ? "is-picked" : ""}`} aria-hidden />
        <input
          id={id}
          type="text"
          autoComplete="off"
          role="combobox"
          aria-expanded={open && results.length > 0}
          aria-controls={`${id}-list`}
          placeholder={placeholder}
          value={value.label}
          onChange={(e) => {
            onChange({ label: e.target.value });
            setOpen(true);
          }}
          onFocus={() => setOpen(true)}
          onBlur={() => (blurTimer.current = window.setTimeout(() => setOpen(false), 150))}
          onKeyDown={onKeyDown}
        />
      </div>
      {open && results.length > 0 && (
        <ul className="place-input__list" id={`${id}-list`} role="listbox">
          {results.map((p, i) => (
            <li
              key={`${p.lat},${p.lon},${i}`}
              role="option"
              aria-selected={i === active}
              className={i === active ? "is-active" : ""}
              onMouseDown={(e) => {
                e.preventDefault();
                window.clearTimeout(blurTimer.current);
                choose(p);
              }}
            >
              {p.label}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
