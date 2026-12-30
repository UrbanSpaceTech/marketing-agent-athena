import { fmtDate } from "../lib/fmt";
import { isQuestion, withinDays } from "../lib/derive";
import type { GoogleReviewRow, OwnPostRow, PostCommentRow, ReviewTotals } from "../types";
import { PlatformTag, PostLink } from "./Posts";

const isNew = (row: { window_date: string }) => withinDays([row], 7).length > 0;

export function CommentList({ comments, posts }: { comments: PostCommentRow[]; posts: OwnPostRow[] }) {
  if (comments.length === 0) return <div className="empty-note">No comments yet.</div>;
  return (
    <div>
      {comments.map((c) => {
        const post = posts.find((p) => p.source_id === c.post_source_id);
        return (
          <div className="feed-item" key={c.id}>
            <div className="feed-meta">
              {post && <PlatformTag platform={post.platform} />}
              <span>{fmtDate(c.window_date)}</span>
              {isQuestion(c.text) && <span className="tag gold">Needs reply</span>}
              {isNew(c) && <span className="tag blue">New</span>}
              <PostLink href={post?.permalink} />
            </div>
            <div className="feed-text">{c.text}</div>
          </div>
        );
      })}
    </div>
  );
}

/** Three stars or fewer is flagged so it stands out. */
export function ReviewList({ reviews }: { reviews: GoogleReviewRow[] }) {
  if (reviews.length === 0) return <div className="empty-note">No reviews yet.</div>;
  return (
    <div>
      {reviews.map((r) => (
        <div className="feed-item" key={r.id}>
          <div className="feed-meta">
            <span className="feed-name">{r.reviewer}</span>
            <span className="stars" role="img" aria-label={`${r.star_rating} out of 5 stars`}>
              {"★".repeat(r.star_rating)}
            </span>
            <span>{fmtDate(r.window_date)}</span>
            {r.star_rating <= 3 && <span className="tag red">Low rating</span>}
            {isNew(r) && <span className="tag blue">New</span>}
          </div>
          {r.comment && <div className="feed-text">{r.comment}</div>}
        </div>
      ))}
    </div>
  );
}

/** Google's own "★ 4.7 from 83 reviews". Without it, an average of the latest reviews,
 *  which are all Zoho sends, or nothing when there are none. */
export function reviewAverage(reviews: GoogleReviewRow[], totals?: ReviewTotals): string | undefined {
  if (totals?.average_rating != null && totals.total_count)
    return `★ ${totals.average_rating.toFixed(1)} from ${totals.total_count.toLocaleString("en-US")} reviews`;
  if (reviews.length === 0) return undefined;
  const avg = reviews.reduce((a, r) => a + r.star_rating, 0) / reviews.length;
  return `★ ${avg.toFixed(1)} from the latest ${reviews.length === 1 ? "review" : `${reviews.length} reviews`}`;
}
