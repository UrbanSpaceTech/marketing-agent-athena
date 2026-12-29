import { useState } from "react";
import { API_BASE } from "../lib/api";
import { PLATFORM_NAMES, PLATFORM_TONES } from "../lib/platforms";
import type { OwnPostRow } from "../types";
import { Ico } from "./Ico";

export function PlatformTag({ platform }: { platform: string }) {
  return <span className={`tag ${PLATFORM_TONES[platform] ?? ""}`}>{PLATFORM_NAMES[platform] ?? platform}</span>;
}

const imageUrl = (post: OwnPostRow) =>
  post.has_image ? `${API_BASE}/data/own-posts/${post.id}/image` : undefined;

/** A small picture for a list row, or an icon when the post has none. */
export function Thumb({ post }: { post: OwnPostRow }) {
  const src = imageUrl(post);
  return src
    ? <img className="thumb" src={src} alt="" loading="lazy" />
    : <div className="thumb" title="No picture"><Ico k="doc" /></div>;
}

/** A larger picture that opens full size on click. Nothing when the post has none. */
export function Picture({ post }: { post: OwnPostRow }) {
  const [open, setOpen] = useState(false);
  const src = imageUrl(post);
  if (!src) return null;
  return (
    <>
      <button type="button" className="thumb lg" aria-label="Enlarge picture" onClick={() => setOpen(true)}>
        <img src={src} alt="" />
      </button>
      {open && (
        <div className="lightbox-overlay" onClick={() => setOpen(false)}>
          <button className="lightbox-close" aria-label="Close">&times;</button>
          <img src={src} alt="Enlarged" className="lightbox-img" onClick={(e) => e.stopPropagation()} />
        </div>
      )}
    </>
  );
}

export function PostLink({ href }: { href?: string }) {
  if (!href) return null;
  return <a href={href} target="_blank" rel="noreferrer">Open post</a>;
}
