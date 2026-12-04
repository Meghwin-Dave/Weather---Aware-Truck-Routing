import { useState } from "react";
import type { PlaceInputValue, PlanRequest } from "../api/types";
import { nextFullHour, toLocalInputValue } from "../lib/format";
import { PlaceInput } from "./PlaceInput";

const INTERVALS = [10, 25, 50] as const;

const EXAMPLES: { name: string; origin: PlaceInputValue; destination: PlaceInputValue }[] = [
  {
    name: "Chicago → Denver",
    origin: { label: "Chicago, Illinois, United States", lat: 41.8756, lon: -87.6244 },
    destination: { label: "Denver, Colorado, United States", lat: 39.7392, lon: -104.9849 },
  },
  {
    name: "Seattle → Salt Lake City",
    origin: { label: "Seattle, Washington, United States", lat: 47.6038, lon: -122.3301 },
    destination: { label: "Salt Lake City, Utah, United States", lat: 40.7596, lon: -111.8868 },
  },
  {
    name: "Dallas → Atlanta",
    origin: { label: "Dallas, Texas, United States", lat: 32.7763, lon: -96.7969 },
    destination: { label: "Atlanta, Georgia, United States", lat: 33.749, lon: -84.3903 },
  },
];

interface Props {
  loading: boolean;
  onSubmit: (req: PlanRequest) => void;
}

export function TripForm({ loading, onSubmit }: Props) {
  const [origin, setOrigin] = useState<PlaceInputValue>(EXAMPLES[0].origin);
  const [destination, setDestination] = useState<PlaceInputValue>(EXAMPLES[0].destination);
  const [departure, setDeparture] = useState(() => toLocalInputValue(nextFullHour()));
  const [load, setLoad] = useState("42000");
  const [interval, setIntervalMiles] = useState<(typeof INTERVALS)[number]>(25);

  const submit = (e: React.FormEvent) => {
    e.preventDefault();
    onSubmit({
      origin,
      destination,
      departure: new Date(departure).toISOString(),
      load_lbs: Number(load),
      interval_miles: interval,
    });
  };

  return (
    <form className="trip-form" onSubmit={submit}>
      <div className="trip-form__places">
        <PlaceInput label="Origin" value={origin} onChange={setOrigin} placeholder="City or address" />
        <button
          type="button"
          className="swap-btn"
          title="Swap origin and destination"
          aria-label="Swap origin and destination"
          onClick={() => {
            setOrigin(destination);
            setDestination(origin);
          }}
        >
          ⇅
        </button>
        <PlaceInput label="Destination" value={destination} onChange={setDestination} placeholder="City or address" />
      </div>

      <div className="trip-form__row">
        <div className="field">
          <label htmlFor="departure">Departure</label>
          <input
            id="departure"
            type="datetime-local"
            required
            value={departure}
            onChange={(e) => setDeparture(e.target.value)}
          />
        </div>
        <div className="field">
          <label htmlFor="load">Load weight</label>
          <div className="input-suffix">
            <input
              id="load"
              type="number"
              min={0}
              max={120000}
              step={500}
              required
              value={load}
              onChange={(e) => setLoad(e.target.value)}
            />
            <span>lb</span>
          </div>
        </div>
      </div>

      <div className="field">
        <span className="field__label" id="interval-label">
          Weather checkpoint every
        </span>
        <div className="segmented" role="radiogroup" aria-labelledby="interval-label">
          {INTERVALS.map((v) => (
            <button
              key={v}
              type="button"
              role="radio"
              aria-checked={interval === v}
              className={interval === v ? "is-on" : ""}
              onClick={() => setIntervalMiles(v)}
            >
              {v} mi
            </button>
          ))}
        </div>
      </div>

      <button className="primary-btn" type="submit" disabled={loading}>
        {loading ? <span className="spinner" aria-hidden /> : null}
        {loading ? "Checking routes & forecasts…" : "Find safest route"}
      </button>

      <div className="examples">
        <span>Try:</span>
        {EXAMPLES.map((ex) => (
          <button
            key={ex.name}
            type="button"
            className="link-btn"
            onClick={() => {
              setOrigin(ex.origin);
              setDestination(ex.destination);
            }}
          >
            {ex.name}
          </button>
        ))}
      </div>
    </form>
  );
}
