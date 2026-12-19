import { Field } from "./ui";
import { WEEKDAYS, type RuleForm } from "../lib/rule";

export function RuleEditor({ value, onChange }: { value: RuleForm; onChange: (value: RuleForm) => void }) {
  const set = (patch: Partial<RuleForm>) => onChange({ ...value, ...patch });
  const toggleDay = (day: number) =>
    set({ days: value.days.includes(day) ? value.days.filter((d) => d !== day) : [...value.days, day] });

  return (
    <fieldset>
      <legend>Repeat</legend>
      <Field label="Mode">
        <select value={value.mode} onChange={(e) => set({ mode: e.target.value as RuleForm["mode"] })}>
          <option value="once">Run once, when submitted</option>
          <option value="every">Every interval</option>
          <option value="dates">On specific dates</option>
        </select>
      </Field>
      {value.mode === "every" && (
        <>
          <div className="row">
            <Field label="Every">
              <input
                type="number"
                min={1}
                value={value.amount}
                onChange={(e) => set({ amount: Number(e.target.value) })}
              />
            </Field>
            <Field label="Unit">
              <select value={value.unit} onChange={(e) => set({ unit: e.target.value as RuleForm["unit"] })}>
                <option value="minutes">minutes</option>
                <option value="hours">hours</option>
                <option value="days">days</option>
              </select>
            </Field>
          </div>
          <label className="check">
            <input
              type="checkbox"
              checked={value.windowEnabled}
              onChange={(e) => set({ windowEnabled: e.target.checked })}
            />
            Only inside a daily time window
          </label>
          {value.windowEnabled && (
            <div className="row">
              <Field label="From">
                <input type="time" value={value.windowStart} onChange={(e) => set({ windowStart: e.target.value })} />
              </Field>
              <Field label="To">
                <input type="time" value={value.windowEnd} onChange={(e) => set({ windowEnd: e.target.value })} />
              </Field>
            </div>
          )}
          <div className="row">
            {WEEKDAYS.map((label, day) => (
              <label key={label} className="check">
                <input type="checkbox" checked={value.days.includes(day)} onChange={() => toggleDay(day)} />
                {label}
              </label>
            ))}
          </div>
        </>
      )}
      {value.mode === "dates" && (
        <>
          <Field label="Dates">
            <textarea rows={3} value={value.dates} onChange={(e) => set({ dates: e.target.value })} />
          </Field>
          <Field label="At or after">
            <input type="time" value={value.at} onChange={(e) => set({ at: e.target.value })} />
          </Field>
        </>
      )}
    </fieldset>
  );
}
