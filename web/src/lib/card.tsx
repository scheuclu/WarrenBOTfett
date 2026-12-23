import "server-only";
import { readFile } from "node:fs/promises";
import { join } from "node:path";
import { ImageResponse } from "next/og";
import { sealPath } from "./guilloche";

export const cardSize = { width: 1200, height: 630 };

const GROUND = "#eff3f3";
const INK = "#0b2229";
const INK_2 = "#4b6168";
const BOT = "#007ea0";
const INDEX = "#e4541b";

const asset = (name: string) => readFile(join(process.cwd(), "assets", name));

type Card = {
  /** One entry per line. */
  title: string[];
  note: string;
  picture:
    | { kind: "portrait"; scores?: { index: string; bot: string } }
    | { kind: "seal"; symbol: string; conviction: number; owned: boolean };
};

/** The image that shows up when a page is shared. */
export async function card({ title, note, picture }: Card): Promise<ImageResponse> {
  const [regular, semibold, portrait] = await Promise.all([
    asset("MonaSans-450.ttf"),
    asset("MonaSans-600.ttf"),
    picture.kind === "portrait" ? asset("portrait.png") : null,
  ]);
  const longest = Math.max(...title.map((line) => line.length));
  const titleSize = Math.min(108, Math.floor(1130 / longest));

  return new ImageResponse(
    <div
      style={{
        width: "100%",
        height: "100%",
        display: "flex",
        justifyContent: "space-between",
        padding: "60px 64px",
        background: GROUND,
        color: INK,
        fontFamily: "Mona",
      }}
    >
      <div style={{ display: "flex", flexDirection: "column", justifyContent: "space-between", width: 640 }}>
        <div style={{ display: "flex", fontSize: 28, fontWeight: 600 }}>WarrenBOTfett</div>
        <div style={{ display: "flex", flexDirection: "column" }}>
          {title.map((line) => (
            <div
              key={line}
              style={{ display: "flex", fontSize: titleSize, fontWeight: 600, lineHeight: 1, letterSpacing: "-0.04em", whiteSpace: "nowrap" }}
            >
              {line}
            </div>
          ))}
          <div style={{ display: "flex", marginTop: 28, fontSize: 27, lineHeight: 1.4, color: INK_2 }}>{note}</div>
        </div>
      </div>

      {picture.kind === "portrait" ? (
        <div style={{ display: "flex", flexDirection: "column", justifyContent: "flex-end", width: 400 }}>
          {/* eslint-disable-next-line @next/next/no-img-element -- next/image does not exist inside a generated image */}
          <img src={`data:image/png;base64,${portrait?.toString("base64")}`} width={400} height={400} alt="" />
          <div style={{ display: "flex", gap: 2, marginTop: 6 }}>
            {[
              { label: "S&P 500", value: picture.scores?.index, color: INDEX },
              { label: "WarrenBOTfett", value: picture.scores?.bot, color: BOT },
            ].map(({ label, value, color }) => (
              <div
                key={label}
                style={{ display: "flex", flexDirection: "column", alignItems: "center", flex: 1, borderTop: `3px solid ${color}`, paddingTop: 10 }}
              >
                {value ? <div style={{ display: "flex", fontSize: 20, color: INK_2 }}>{label}</div> : null}
                {value ? <div style={{ display: "flex", fontSize: 34, fontWeight: 600 }}>{value}</div> : null}
              </div>
            ))}
          </div>
        </div>
      ) : (
        <div style={{ display: "flex", alignItems: "center", justifyContent: "center", width: 430, position: "relative" }}>
          <svg width={430} height={430} viewBox="0 0 430 430">
            <path
              d={sealPath(picture.symbol, picture.conviction, 215)}
              fill="none"
              stroke={picture.owned ? BOT : INK}
              strokeOpacity={0.8}
              strokeWidth={0.9}
            />
          </svg>
          <div style={{ position: "absolute", display: "flex", fontSize: 27, fontWeight: 600, color: picture.owned ? BOT : INK }}>
            {picture.symbol.split(".")[0]}
          </div>
        </div>
      )}
    </div>,
    {
      ...cardSize,
      fonts: [
        { name: "Mona", data: regular, weight: 400, style: "normal" },
        { name: "Mona", data: semibold, weight: 600, style: "normal" },
      ],
    },
  );
}

/** Break a title into short lines, since the card cannot measure text. */
export function lines(text: string, width = 14): string[] {
  const result: string[] = [];
  for (const word of text.split(" ")) {
    const last = result.at(-1);
    if (last !== undefined && `${last} ${word}`.length <= width) result[result.length - 1] = `${last} ${word}`;
    else result.push(word);
  }
  return result;
}
