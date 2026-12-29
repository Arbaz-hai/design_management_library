import React, { useState } from "react";
import {
  ArrowUpRight,
  Box,
  Database,
  ScanSearch,
  Workflow,
} from "lucide-react";

// Oblique architectural projection. All floor plates share the same grid.
const project = (x, y, z) => [313 + (x - y) * 1.12, 256 + (x + y) * 0.46 - z];
function Block({
  x,
  y,
  z,
  w,
  d,
  h,
  top = "#413664",
  left = "#251c42",
  right = "#191933",
  glass = false,
}) {
  const a = [x, y, z],
    b = [x + w, y, z],
    c = [x + w, y + d, z],
    e = [x, y + d, z];
  const lift = ([i, j, k]) => [i, j, k + h];
  const face = (points, fill) => (
    <polygon
      points={points.map((p) => project(...p).join(",")).join(" ")}
      fill={fill}
    />
  );
  return (
    <g>
      {face([e, c, lift(c), lift(e)], left)}
      {face([b, c, lift(c), lift(b)], right)}
      {face([a, b, c, e].map(lift), top)}
      {glass &&
        Array.from({ length: Math.floor(w / 10) }, (_, i) => (
          <path
            key={i}
            d={"M" + project(x + i * 10, y + d, z) + "v-" + h}
            opacity=".65"
          />
        ))}
      {glass &&
        Array.from({ length: Math.floor(d / 14) }, (_, i) => (
          <path
            key={i}
            d={"M" + project(x + w, y + i * 14, z) + "v-" + h}
            opacity=".45"
          />
        ))}
    </g>
  );
}
export function Blueprint() {
  const [offset, set] = useState(false);
  return (
    <button
      className="blueprint"
      aria-pressed={offset}
      onClick={() => set(!offset)}
    >
      <svg viewBox="0 0 630 510" aria-hidden="true">
        <defs>
          <linearGradient id="pane" x2="1" y2=".6">
            <stop stopColor="#56339a" />
            <stop offset="1" stopColor="#172546" />
          </linearGradient>
        </defs>
        <g stroke="#9387ec" strokeWidth=".65" fill="none">
          {Array.from({ length: 23 }, (_, i) => (
            <path
              opacity=".28"
              key={i}
              d={
                "M" +
                project(i * 20 - 90, -160, 0) +
                "l600 246 M" +
                project(-160, i * 20 - 90, 0) +
                "l-600 246"
              }
            />
          ))}
          <path
            strokeDasharray="4 5"
            d="M72 58V405 M555 69V434 M312 15V487 M32 370H610"
          />
          <Block x={-12} y={-10} z={0} w={235} d={223} h={5} />
          <Block
            x={8}
            y={8}
            z={5}
            w={190}
            d={156}
            h={79}
            glass
            left="url(#pane)"
          />
          <Block
            x={14}
            y={166}
            z={6}
            w={62}
            d={15}
            h={78}
            glass
            left="#39255e"
          />
          <Block
            x={115}
            y={164}
            z={6}
            w={61}
            d={14}
            h={78}
            glass
            left="#15142c"
          />
          {Array.from({ length: 6 }, (_, i) => (
            <Block
              key={i}
              x={77}
              y={173}
              z={6 + i * 2}
              w={38}
              d={36 - i * 5}
              h={2}
            />
          ))}
          <g
            className="upper"
            style={{ transform: offset ? "translateY(-42px)" : "none" }}
          >
            <Block
              x={-8}
              y={-3}
              z={84}
              w={225}
              d={196}
              h={9}
              top="#62588b"
              left="#7863ac"
            />
            <Block
              x={8}
              y={9}
              z={93}
              w={187}
              d={158}
              h={72}
              glass
              left="url(#pane)"
              right="#192c46"
            />
            <Block
              x={112}
              y={169}
              z={93}
              w={99}
              d={32}
              h={72}
              glass
              left="#7454b6"
            />
            <Block x={9} y={171} z={93} w={4} d={5} h={72} />
            <Block
              x={-6}
              y={-3}
              z={165}
              w={226}
              d={207}
              h={9}
              top="#51427f"
              left="#a597db"
            />
            <Block x={12} y={12} z={174} w={189} d={165} h={2} top="#2b234b" />
            <Block
              x={47}
              y={47}
              z={176}
              w={102}
              d={55}
              h={9}
              top="url(#pane)"
            />
            {Array.from({ length: 9 }, (_, i) => (
              <path
                key={i}
                d={"M" + project(47 + 10 * i, 47, 185) + "l-61.6 25.3"}
              />
            ))}
          </g>
          <path stroke="#38bdf8" d="M432 209l94-100h79M171 296l-80 -71H18" />
          <circle cx="432" cy="209" r="4" fill="#38bdf8" />
        </g>
        <g fontSize="11" fontFamily="Mono,monospace" fill="#c4b5fd">
          <text x="522" y="99">
            02 / SLAB
          </text>
          <text x="18" y="216">
            01 / CORE
          </text>
        </g>
      </svg>
      <span>{offset ? "− ASSEMBLE" : "＋ EXPLODE"} / AXONOMETRIC STUDY</span>
    </button>
  );
}
export function Pipeline({ stats }) {
  const stages = window.DML_HOSTED
    ? [
        [
          Box,
          "Source",
          "MIT Indoor Scenes photographs stay with the original source. Use the record link to inspect an original for research.",
        ],
        [
          Database,
          "Index",
          stats.count.toLocaleString("en-US") +
            " research references, indexed by category, file name and derived keywords.",
        ],
        [
          Workflow,
          "Retrieve",
          "Filter by room type or enter words that describe the interior. The public catalogue uses keyword matching.",
        ],
        [
          ScanSearch,
          "Rank",
          "Results matching all search terms appear first. When there is no complete match, results are ordered by the number of matched terms.",
        ],
      ]
    : [
        [
          Box,
          "Source",
          "Images and rendered sheets produce previews. IFC files are indexed as text.",
        ],
        [
          Database,
          "Index",
          stats.vectors
            ? stats.vectors.toLocaleString() +
              " vectors · CLIP ViT-B/32 · " +
              stats.dimensions +
              " dimensions. Studio stores normalized vectors and FTS5 captions in SQLite."
            : "SQLite FTS5 captions are searchable. No image vectors in this catalogue.",
        ],
        [
          Workflow,
          "Retrieve",
          "Text matches use BM25 with phrase and synonym weighting. With model files and indexed vectors, CLIP adds cosine similarity. The separate classic API uses Qdrant.",
        ],
        [
          ScanSearch,
          "Rank",
          "Studio returns up to five distinct source views for ranked queries. Open Why this result? to inspect the available scores.",
        ],
      ];
  const [i, set] = useState(1);
  return (
    <section className="pipeline">
      <small>RETRIEVAL / STUDIO</small>
      <h2>How discovery works</h2>
      <div className="flow">
        {stages.map(([Icon, title], j) => (
          <button key={title} aria-pressed={i === j} onClick={() => set(j)}>
            <Icon />
            {title}
            <ArrowUpRight />
          </button>
        ))}
      </div>
      <p aria-live="polite">{stages[i][2]}</p>
    </section>
  );
}
