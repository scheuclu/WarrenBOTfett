"use client";

import Image from "next/image";
import { useState } from "react";
import portrait from "@/assets/portrait-video.webp";
import s from "./episode.module.css";

/** Looks like the video's first frame. YouTube is not contacted before someone presses play. */
export function Player({ id, title, date }: { id: string; title: string; date: string }) {
  const [playing, setPlaying] = useState(false);
  if (playing) {
    return (
      <iframe
        ref={(frame) => frame?.focus()}
        className={s.screen}
        src={`https://www.youtube-nocookie.com/embed/${id}?autoplay=1&playsinline=1&rel=0`}
        title={title}
        allow="autoplay; encrypted-media; fullscreen; picture-in-picture"
        referrerPolicy="strict-origin-when-cross-origin"
      />
    );
  }
  return (
    <button type="button" className={s.screen} onClick={() => setPlaying(true)} aria-label={`Play the video: ${title}`}>
      <span className={s.top}>
        <b>WarrenBOTfett</b>
        <span>{date}</span>
      </span>
      <Image src={portrait} alt="" sizes="300px" className={s.face} />
      <span className={s.play}>
        <svg viewBox="0 0 24 24" aria-hidden="true">
          <path d="M7 4.5v15l12.5-7.5z" />
        </svg>
        Play
      </span>
    </button>
  );
}
