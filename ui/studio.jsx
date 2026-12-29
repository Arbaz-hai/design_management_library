import React, { useEffect, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import {
  Layers3,
  Mic,
  Square,
  ArrowUpRight,
  Upload,
  Search,
  X,
  Download,
  FileText,
  ChevronLeft,
  ChevronRight,
  Plus,
  LayoutGrid,
  FolderOpen,
  LoaderCircle,
} from "lucide-react";
import {
  ArrowRight,
  ImagePlus,
  PanelLeft,
  PanelRight,
  ScanSearch,
  Heart,
  House,
  History,
  Bookmark,
  ChartNoAxesColumn,
  Settings,
  Database,
  FolderPlus,
  Maximize,
  Minus,
  Ellipsis,
  Files,
  Box,
  SlidersHorizontal,
  Columns3,
  List,
} from "lucide-react";
import { Blueprint, Pipeline } from "./Atlas";
import "./studio.css";

const endpoint = "/library";
const media = (item, type) => endpoint + "/assets/" + item.id + "/" + type;
const groupName = (name) =>
  ({
    Livingroom: "Living room",
    Grocerystore: "Grocery store",
    Waitingroom: "Waiting room",
    Trainstation: "Train station",
    Laboratorywet: "Wet laboratory",
    Kindergarden: "Kindergarten",
    Prisoncell: "Prison cell",
    Dentaloffice: "Dental office",
  })[name] || name;
async function api(path, options) {
  const r = await fetch(endpoint + path, options);
  if (!r.headers.get("content-type")?.includes("application/json"))
    throw Error("Library unavailable (" + r.status + "). Please retry.");
  const data = await r.json();
  if (!r.ok) throw Error(data.detail || "The request failed.");
  return data;
}

function Modal({ close, children }) {
  const ref = useRef(null);
  useEffect(() => {
    const el = ref.current;
    el.showModal();
    return () => el.close();
  }, []);
  return (
    <dialog
      aria-label="Design workspace dialog"
      ref={ref}
      onCancel={(e) => {
        e.preventDefault();
        close();
      }}
      onClick={(e) => {
        if (e.target === ref.current) close();
      }}
    >
      <div className="modalInner">
        <button className="close icon" aria-label="Close" onClick={close}>
          <X />
        </button>
        {children}
      </div>
    </dialog>
  );
}
const source = "FatimaSaadNaik/indoor-scenes-dataset";
const viewer =
  "https://huggingface.co/datasets/" + source + "/viewer/default/train?row=";
// Share requests across cards, the inspector and the comparison viewer.
const previewBatches = new Map();
let retryAfter = 0;
function getPreview(row) {
  const block = Math.floor(row / 100);
  const now = Date.now();
  let entry = previewBatches.get(block);
  if (!entry || entry.until <= now) {
    if (now < retryAfter) return Promise.reject(new Error("Source busy"));
    const promise = fetch(endpoint + "/preview-links/" + block, {
      signal: AbortSignal.timeout(20000),
    })
      .then((response) => {
        if (!response.ok) {
          const seconds = Number(response.headers.get("Retry-After"));
          if (seconds > 0) retryAfter = Date.now() + seconds * 1000;
          throw Error("Preview unavailable");
        }
        return response.json();
      })
      .catch((err) => {
        previewBatches.delete(block);
        throw err;
      });
    entry = { promise, until: now + 240000 };
    previewBatches.set(block, entry);
  }
  return entry.promise.then((links) => {
    if (!links[row]) throw Error("Record not found");
    return links[row];
  });
}
function ResearchImage({ item }) {
  const ref = useRef(null);
  const [url, setUrl] = useState("");
  const [retry, setRetry] = useState(0);
  useEffect(() => {
    if (url) return;
    let active = true;
    const observer = new IntersectionObserver(
      ([entry]) => {
        if (!entry.isIntersecting) return;
        observer.disconnect();
        getPreview(item.row)
          .then((src) => {
            if (active) setUrl(src);
          })
          .catch(() => {
            if (active) setUrl("failed");
          });
      },
      { rootMargin: "240px" },
    );
    observer.observe(ref.current);
    return () => {
      active = false;
      observer.disconnect();
    };
  }, [url, item.row, retry]);
  useEffect(() => {
    if (url !== "failed") return;
    function reload() {
      setUrl("");
      setRetry((n) => n + 1);
    }
    window.addEventListener("retry-previews", reload);
    window.addEventListener("online", reload);
    const timer =
      retry < 1
        ? setTimeout(reload, Math.max(5000, retryAfter - Date.now() + 1000))
        : null;
    return () => {
      clearTimeout(timer);
      window.removeEventListener("online", reload);
      window.removeEventListener("retry-previews", reload);
    };
  }, [url, retry]);
  if (!url || url === "failed")
    return (
      <div ref={ref} className="paper">
        {url ? "Photo unavailable · Select for source" : "Loading photo…"}
      </div>
    );
  return (
    <img
      src={url}
      decoding="async"
      referrerPolicy="no-referrer"
      alt={item.category}
      onError={() => {
        setUrl("failed");
      }}
    />
  );
}
function RetryPhotos() {
  return (
    <button onClick={() => window.dispatchEvent(new Event("retry-previews"))}>
      Retry photos
    </button>
  );
}
function ImageView({ item }) {
  if (item.row != null) return <ResearchImage key={item.row} item={item} />;
  return item.width ? (
    <img
      loading="lazy"
      decoding="async"
      src={media(item, "preview")}
      alt={item.title}
    />
  ) : (
    <div className="paper">
      <FileText size={46} /> File information only
    </div>
  );
}
function UploadForm({ close, refresh }) {
  const [files, setFiles] = useState([]),
    [log, setLog] = useState([]),
    [busy, setBusy] = useState(false);
  const input = useRef(null);
  async function run() {
    setBusy(true);
    setLog([]);
    const failed = [];
    input.current.value = "";
    for (const file of files) {
      try {
        if (!file.size || file.size > 104857600)
          throw Error("Choose a nonempty file up to 100 MB.");
        const body = new FormData();
        body.append("file", file);
        const data = await api("/upload", { method: "POST", body });
        if (!data.indexed) failed.push(file);
        setLog((old) => [
          ...old,
          file.name +
            " — " +
            data.new_views +
            " new views, " +
            (data.indexed - data.new_views) +
            " already indexed. " +
            data.issues.join(" "),
        ]);
      } catch (e) {
        failed.push(file);
        setLog((old) => [...old, file.name + " — " + e.message]);
      }
    }
    setBusy(false);
    setFiles(failed);
    refresh();
  }
  return (
    <Modal
      close={() => {
        if (!busy) close();
      }}
    >
      <div className="details">
        <small>Library intake</small>
        <h2>Import files</h2>
        <p>
          Upload images, ZIP archives, DWG or DXF drawings, PDFs, DOCX
          documents, IFC text and CSV schedules. DWG requires LibreDWG. Files
          are visible to everyone with access to this server.
        </p>
        <button
          className="drop"
          disabled={busy}
          onClick={() => input.current.click()}
          onDragOver={(e) => e.preventDefault()}
          onDrop={(e) => {
            e.preventDefault();
            if (!busy) {
              setLog([]);
              setFiles(Array.from(e.dataTransfer.files));
            }
          }}
        >
          <Upload />
          <strong>
            {files.length
              ? files.length + " selected"
              : "Choose files or drop them here"}
          </strong>
          <span>Up to 100 MB per file</span>
        </button>
        <input
          type="file"
          hidden
          multiple
          ref={input}
          onChange={(e) => {
            setLog([]);
            setFiles(Array.from(e.target.files));
          }}
        />
        {files.length > 0 && <p>{files.map((f) => f.name).join(", ")}</p>}
        <button
          className="solid"
          disabled={busy || !files.length}
          onClick={run}
        >
          {busy ? <LoaderCircle className="spin" /> : <Plus size={16} />}{" "}
          {busy
            ? "Processing files…"
            : log.length
              ? "Retry selected files"
              : "Process files"}
        </button>
        {busy && (
          <progress
            aria-label="Files processed"
            max={files.length}
            value={log.length}
          />
        )}
        <div role="status">
          {log.map((v, i) => (
            <p key={i}>{v}</p>
          ))}
        </div>
      </div>
    </Modal>
  );
}
let voiceWorker;
async function localTranscript(blob) {
  const decoded = await new OfflineAudioContext(
    1,
    16000,
    16000,
  ).decodeAudioData(await blob.arrayBuffer());
  const samples = decoded.getChannelData(0);
  if (!samples.some((n) => Math.abs(n) > 0.004))
    throw Error("No speech detected. Check microphone access.");
  voiceWorker ??= new Worker("/studio-static/voice.js", { type: "module" });
  return new Promise((resolve, reject) => {
    const fail = () => {
      clearTimeout(timeout);
      voiceWorker.terminate();
      voiceWorker = undefined;
      reject(
        Error(
          "Whisper could not load. Switch off on-device voice or type your search.",
        ),
      );
    };
    const timeout = setTimeout(fail, 150000);
    voiceWorker.onerror = fail;
    voiceWorker.onmessage = ({ data }) => {
      clearTimeout(timeout);
      if (data.error) return fail();
      resolve({ text: data.result.replace(/[.?!]+$/, "") });
    };
    voiceWorker.postMessage({ samples });
  });
}
const hosted = !!window.DML_HOSTED;
const title = (a) => (a.row != null ? groupName(a.category) : a.title);
const fmtBytes = (a) =>
  a.bytes != null ? Math.ceil(a.bytes / 1024).toLocaleString() + " KB" : "";
const pages = [
  ["Overview", House],
  ["AI Search", ScanSearch],
  ["Design Library", LayoutGrid],
  ["Collections", FolderOpen],
  ["Recent Files", History],
  ["Favorites", Heart],
  ["Upload Assets", Upload],
  ["Indexing Status", Database],
  ["Analytics", ChartNoAxesColumn],
  ["Settings", Settings],
];
function useSaved(key, initial) {
  const k = "dml.v1." + key;
  const [x, set] = useState(() => {
    try {
      const data = JSON.parse(localStorage.getItem(k)) ?? initial;
      if (hosted && Array.isArray(data)) {
        const keep = (a) => a.row != null;
        if (key === "recent" || key === "favorites") return data.filter(keep);
        if (key === "collections")
          return data.map((c) => ({ ...c, items: c.items.filter(keep) }));
      }
      return data;
    } catch {
      return initial;
    }
  });
  useEffect(() => {
    try {
      localStorage.setItem(k, JSON.stringify(x));
    } catch {
      console.warn("Storage unavailable");
    }
  }, [x]);
  return [x, set];
}
function Icon({ label, children, on, ...rest }) {
  return (
    <button
      type="button"
      className="icon"
      title={label}
      aria-label={label}
      aria-pressed={on}
      {...rest}
    >
      {children}
    </button>
  );
}
function Viewer({ assets, close }) {
  const [zoom, set] = useState(1);
  return (
    <Modal close={close}>
      <div className="bar">
        <Icon label="Zoom out" onClick={() => set(Math.max(0.5, zoom - 0.5))}>
          <Minus />
        </Icon>
        <button onClick={() => set(1)}>{zoom * 100}%</button>
        <Icon label="Zoom in" onClick={() => set(Math.min(5, zoom + 0.5))}>
          <Plus />
        </Icon>
      </div>
      <div className="compare">
        {assets.map((a) => (
          <div key={a.id}>
            <h3>{a.name}</h3>
            <div
              className="pan"
              onPointerDown={(e) => {
                e.currentTarget.setPointerCapture(e.pointerId);
              }}
              onPointerMove={(e) => {
                if (e.currentTarget.hasPointerCapture(e.pointerId))
                  e.currentTarget.scrollBy(-e.movementX, -e.movementY);
              }}
            >
              <div style={{ width: zoom * 100 + "%" }}>
                <ImageView item={a} />
              </div>
            </div>
            <small>
              {a.format} · {a.view} {fmtBytes(a)}
            </small>
          </div>
        ))}
      </div>
    </Modal>
  );
}
function Analytics({ stats, activity, sets }) {
  const avg = activity.reduce((n, a) => n + a.ms, 0) / (activity.length || 1);
  const peak = Math.max(1, ...activity.map((a) => a.ms));
  const methods = {};
  activity.forEach((a) => (methods[a.method] = (methods[a.method] || 0) + 1));
  return (
    <section className="analytics">
      <small>LIBRARY / LIVE SNAPSHOT</small>
      <h1>Analytics</h1>
      <div className="kpis">
        {[
          ["Indexed views", stats.count],
          hosted
            ? ["Categories", stats.groups.length]
            : ["Vectors", stats.vectors],
          ["Collections", sets.length],
          ["Searches", activity.length],
        ].map(([k, v]) => (
          <div key={k}>
            {k}
            <h2>{v.toLocaleString()}</h2>
          </div>
        ))}
      </div>
      <h3>Indexed formats</h3>
      {stats.formats.map((f) => (
        <label key={f.format}>
          {f.format}
          <progress aria-label={f.format} max={stats.count || 1} value={f.n} />
          {f.n}
        </label>
      ))}
      <h3>Search time · this session</h3>
      {activity.length ? (
        <>
          <svg
            viewBox="0 0 500 90"
            role="img"
            aria-label={
              "Search time in milliseconds " +
              activity.map((a) => a.ms).join(", ")
            }
          >
            <polyline
              fill="none"
              stroke="#38bdf8"
              strokeWidth="2"
              points={activity
                .map((a, i) =>
                  [
                    4 + (490 * i) / Math.max(1, activity.length - 1),
                    85 - (a.ms / peak) * 80,
                  ].join(","),
                )
                .join(" ")}
            />
            {activity.map((a, i) => (
              <circle
                key={i}
                cx={4 + (490 * i) / Math.max(1, activity.length - 1)}
                cy={85 - (a.ms / peak) * 80}
                r="3"
                fill="#a78bfa"
              />
            ))}
          </svg>
          <p>
            Mean response {Math.round(avg)} ms ·{" "}
            {Object.entries(methods)
              .map(([m, n]) => m + " × " + n)
              .join(" / ")}
          </p>
        </>
      ) : (
        <p>Run a search to measure response time.</p>
      )}
    </section>
  );
}
function App() {
  const [screen, setScreen] = useState("Overview"),
    [modal, show] = useState(""),
    [stats, summary] = useState({
      count: 0,
      vectors: 0,
      groups: [],
      clusters: [],
      formats: [],
    }),
    [revision, refresh] = useState(0);
  const [value, setValue] = useState(""),
    [q, setQ] = useState(""),
    [category, cat] = useState(""),
    [fmt, format] = useState(""),
    [mode, choose] = useState("hybrid"),
    [sort, order] = useState("rank"),
    [page, setPage] = useState(0),
    [ref, reference] = useState(null);
  const [result, update] = useState({ items: [], total: 0 }),
    [busy, loading] = useState(true),
    [error, setError] = useState(""),
    [active, inspect] = useState(null),
    [checked, check] = useState([]),
    [zoom, view] = useState([]),
    [filters, filter] = useState(false),
    [sidebar, expand] = useState(innerWidth > 900),
    [right, panel] = useState(false);
  const [style, layout] = useSaved("layout", "grid"),
    [size, resize] = useSaved("size", 235),
    [recent, remember] = useSaved("recent", []),
    [favorites, star] = useSaved("favorites", []),
    [tags, tag] = useSaved("tags", {}),
    [sets, save] = useSaved("collections", []),
    [collection, openSet] = useState(""),
    [history, recall] = useSaved("history", []),
    [saved, bookmark] = useSaved("saved", []),
    [activity, log] = useState([]),
    [command, key] = useState(""),
    [name, rename] = useState("");
  const [voice, setVoice] = useState(""),
    [localVoice, setLocalVoice] = useState(
      !window.SpeechRecognition && !window.webkitSpeechRecognition,
    );
  const recorder = useRef(null),
    timer = useRef(null),
    input = useRef(),
    file = useRef();
  const research = hosted,
    home = screen === "Overview",
    local = ["Favorites", "Recent Files", "Collections"].includes(screen),
    close = () => show("");
  const current = sets.find((s) => s.name === collection);
  const fav = (a) => favorites.some((i) => i.id === a.id);
  function toggle(a) {
    star(fav(a) ? favorites.filter((i) => i.id !== a.id) : [a, ...favorites]);
  }
  function select(a) {
    inspect(a);
    document.querySelector(".inspector")?.scrollTo(0, 0);
    panel(true);
    remember((old) => [a, ...old.filter((i) => i.id !== a.id)].slice(0, 40));
  }
  function reset() {
    cat("");
    format("");
    setPage(0);
    setValue("");
    setQ("");
    reference(null);
    order("rank");
    check([]);
    panel(false);
    inspect(null);
    openSet("");
    setError("");
  }
  function go(s) {
    close();
    if (innerWidth <= 900) expand(false);
    if (s === "Upload Assets") {
      show("upload");
      return;
    }
    reset();
    filter(false);
    setScreen(s);

    window.scrollTo(0, 0);
    if (s === "AI Search") requestAnimationFrame(() => input.current?.focus());
  }
  function search(text) {
    panel(false);
    inspect(null);
    close();
    reference(null);
    setPage(0);
    setValue(text);
    setQ(text.trim());
    if (q === text.trim() && q) refresh((r) => r + 1);
    if (home || local) {
      setScreen("AI Search");
      window.scrollTo(0, 0);
    }
    if (text.trim())
      recall((h) =>
        [text.trim(), ...h.filter((t) => t !== text.trim())].slice(0, 10),
      );
  }
  function byImage(image) {
    if (!image) return;
    if (!stats.image) {
      show("image");
      return;
    }
    if (
      image instanceof File &&
      (!/^image\/(png|jpeg|webp)$/.test(image.type) || image.size > 12582912)
    ) {
      setError("Choose a PNG, JPEG or WebP up to 12 MB.");
      return;
    }
    go("AI Search");
    reference(image);
  }
  useEffect(() => {
    const handle = (e) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        if (!document.querySelector("dialog[open]")) {
          key("");
          show("commands");
        }
      }
      if (e.key === "Escape" && !document.querySelector("dialog[open]")) {
        panel(false);
        filter(false);
        if (innerWidth <= 900) expand(false);
      }
    };
    const narrow = window.matchMedia("(max-width:900px)");
    const resizeNav = () => expand(!narrow.matches);
    narrow.addEventListener("change", resizeNav);
    window.addEventListener("keydown", handle);
    return () => {
      narrow.removeEventListener("change", resizeNav);
      window.removeEventListener("keydown", handle);
    };
  }, []);
  useEffect(() => {
    api("/summary")
      .then(summary)
      .catch((e) => setError(e.message));
  }, [revision]);
  const groups = stats.groups;
  useEffect(() => {
    let alive = true;
    document.querySelector(".desk")?.scrollTo(0, 0);
    const controller = new AbortController();
    loading(true);
    setError("");
    async function run() {
      const start = performance.now();
      let data;
      if (local) {
        let matches =
          screen === "Favorites"
            ? favorites
            : screen === "Recent Files"
              ? recent
              : current?.items || [];
        matches = [...matches];
        if (sort === "name")
          matches.sort((a, b) => a.name.localeCompare(b.name));
        if (sort === "size")
          matches.sort((a, b) => (b.bytes || 0) - (a.bytes || 0));
        data = {
          items: matches.slice(page * 18, page * 18 + 18),
          total: matches.length,
          method: "On this device",
        };
      } else {
        const params = new URLSearchParams({
          fmt,
          ...(category.startsWith("cluster:")
            ? { cluster: category.slice(8) }
            : { category }),
        });
        const options = { signal: controller.signal };
        if (ref instanceof File) {
          const body = new FormData();
          body.append("file", ref);
          data = await api("/similarity?" + params, {
            ...options,
            body,
            method: "POST",
          });
        } else {
          Object.entries({
            q,
            page,
            mode,
            sort,
            explain: true,
            similar: ref?.id || "",
          }).forEach(([k, v]) => params.set(k, v));
          data = await api("/assets?" + params, options);
        }
      }
      if (!alive) return;
      if (q || ref) {
        data.ms = Math.round(performance.now() - start);
        log((old) => [...old.slice(-99), { ms: data.ms, method: data.method }]);
      }
      update(data);
      loading(false);
    }
    const id = setTimeout(
      () =>
        run().catch((e) => {
          if (alive) {
            setError(e.message);
            loading(false);
            update({ items: [], total: 0 });
          }
        }),
      q ? 180 : 0,
    );
    return () => {
      alive = false;
      clearTimeout(id);
      controller.abort();
    };
  }, [
    q,
    ref,
    category,
    fmt,
    mode,
    sort,
    page,
    revision,

    screen,
    local ? favorites : null,
    screen === "Recent Files" ? recent : null,
    current,
  ]);
  async function record() {
    if (recorder.current?.state === "recording") {
      recorder.current.stop();
      return;
    }
    if (window.DML_HOSTED && !localVoice) {
      const Recognition =
        window.SpeechRecognition || window.webkitSpeechRecognition;
      if (!Recognition) {
        setError(
          "Voice search is unavailable in this browser. Type a search instead.",
        );
        return;
      }
      if (voice === "recording") {
        recorder.current?.stop();
        return;
      }
      try {
        const speech = new Recognition();
        recorder.current = speech;
        speech.lang = "en-IN";
        speech.onresult = (event) => search(event.results[0][0].transcript);
        speech.onerror = () =>
          setError(
            "Could not hear your search. Check microphone access or type a query.",
          );
        speech.onend = () => {
          recorder.current = null;
          setVoice("");
        };
        setError("");
        speech.start();
        setVoice("recording");
      } catch (error) {
        setVoice("");
        setError(error.message);
      }
      return;
    }
    let stream;
    setError("");
    try {
      setVoice("requesting");
      stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const mic = new MediaRecorder(stream);
      recorder.current = mic;
      const chunks = [];
      setVoice("recording");
      mic.ondataavailable = (e) => chunks.push(e.data);
      mic.onstop = async () => {
        clearTimeout(timer.current);
        stream.getTracks().forEach((t) => t.stop());
        setVoice("transcribing");
        try {
          const body = new FormData();
          body.append(
            "file",
            new Blob(chunks, { type: mic.mimeType }),
            "command.webm",
          );
          const data = window.DML_HOSTED
            ? await localTranscript(body.get("file"))
            : await api("/voice", { method: "POST", body });
          if (data.text) search(data.text);
          else setError("No speech detected. Try recording again.");
        } catch (e) {
          setError(e.message);
        } finally {
          setVoice("");
        }
      };
      mic.start();
      timer.current = setTimeout(
        () => {
          if (mic.state === "recording") mic.stop();
        },
        window.DML_HOSTED ? 30000 : 60000,
      );
    } catch (e) {
      stream?.getTracks().forEach((t) => t.stop());
      setVoice("");
      setError(e.message);
    }
  }
  const brand = (
    <button className="brand" onClick={() => go("Overview")}>
      <Layers3 />
      DML
    </button>
  );
  const suggestions = hosted
    ? [
        "Living room",
        "Wooden table",
        "Kitchen island",
        "Bookstore",
        "Warehouse",
      ]
    : [
        "Kitchen with a table",
        "Living room with window seat",
        "Two-bedroom apartment layout",
      ];
  const bar = (
    <form
      className="search"
      onSubmit={(e) => {
        e.preventDefault();
        search(value);
      }}
      onDragOver={(e) => e.preventDefault()}
      onDrop={(e) => {
        e.preventDefault();
        byImage(e.dataTransfer.files[0]);
      }}
    >
      <Search />
      <input
        ref={input}
        aria-label="Search designs"
        placeholder={
          stats.image
            ? "Describe a design or drop an image…"
            : "Search by keyword or file name…"
        }
        maxLength={500}
        value={value}
        onChange={(e) => setValue(e.target.value)}
      />
      {(value || ref) && (
        <Icon
          label="Clear search"
          onClick={() => {
            panel(false);
            inspect(null);
            setValue("");
            setQ("");
            setPage(0);
            reference(null);
          }}
        >
          <X />
        </Icon>
      )}
      <Icon
        label="Search by image"
        onClick={() => (stats.image ? file.current.click() : show("image"))}
      >
        <ImagePlus />
      </Icon>
      <Icon
        label={voice === "recording" ? "Stop recording" : "Voice search"}
        on={!!voice}
        disabled={["requesting", "transcribing"].includes(voice)}
        onClick={record}
      >
        {voice === "recording" ? <Square /> : <Mic />}
      </Icon>
      <button className="solid" aria-label="Run search">
        <ArrowRight />
      </button>
    </form>
  );
  const suggestionsBar = (
    <div className="chips">
      {suggestions.map((t) => (
        <button key={t} onClick={() => search(t)}>
          {t}
        </button>
      ))}
    </div>
  );
  const items = result.items;
  const msg = (
    <div aria-live="polite">
      {voice && <p>{voice}…</p>}
      {error && (
        <p role="alert">
          {error} <button onClick={() => refresh((x) => x + 1)}>Retry</button>
        </p>
      )}
    </div>
  );
  const card = (a) => (
    <article
      className={"card " + (active?.id === a.id ? "chosen" : "")}
      key={a.id}
      onContextMenu={(e) => {
        e.preventDefault();
        select(a);
        show("actions");
      }}
    >
      <button
        className="thumb"
        title={"Inspect " + a.name}
        onClick={() => select(a)}
      >
        <span className="srOnly">Inspect {a.name}</span>
        <ImageView item={a} />
        <span>
          {a.width ? a.width + " × " + a.height + " · " : ""}
          {fmtBytes(a) || a.category}
        </span>
      </button>
      {!home && (
        <input
          type="checkbox"
          checked={checked.some((c) => c.id === a.id)}
          aria-label={"Select " + a.name}
          onChange={(e) =>
            check(
              e.target.checked
                ? [...checked, a]
                : checked.filter((c) => c.id !== a.id),
            )
          }
        />
      )}
      <section>
        <button className="caption" onClick={() => select(a)}>
          <strong>{title(a)}</strong>
          <small>
            {a.format} ·{" "}
            {a.evidence
              ? "Rank " + a.evidence.rank.toFixed(3)
              : tags[a.id] || (a.row != null ? "#" + a.row : a.category)}
          </small>
        </button>
        <Icon
          label={fav(a) ? "Remove favorite" : "Favorite"}
          on={fav(a)}
          onClick={() => toggle(a)}
        >
          <Heart fill={fav(a) ? "currentColor" : "none"} />
        </Icon>
        <Icon
          label="Asset actions"
          onClick={() => {
            select(a);
            show("actions");
          }}
        >
          <Ellipsis />
        </Icon>
      </section>
    </article>
  );
  function addTo(n, list) {
    n = n.trim();
    if (!n) return;
    const found = sets.find((s) => s.name === n);
    save(
      found
        ? sets.map((s) =>
            s !== found
              ? s
              : {
                  name: n,
                  items: [
                    ...new Map(
                      [...s.items, ...list].map((i) => [i.id, i]),
                    ).values(),
                  ],
                },
          )
        : [...sets, { name: n, items: list }],
    );
    rename("");
    check([]);
    close();
  }
  const actions = active && (
    <div className="actions">
      <button
        onClick={() => {
          view([active]);
          show("viewer");
        }}
      >
        <Maximize />
        Full preview
      </button>
      <button onClick={() => show("single")}>
        <FolderPlus />
        Add to collection
      </button>
      {current && (
        <button
          onClick={() => {
            save(
              sets.map((s) =>
                s === current
                  ? { ...s, items: s.items.filter((a) => a.id !== active.id) }
                  : s,
              ),
            );
            panel(false);
            close();
          }}
        >
          Remove from collection
        </button>
      )}
      {active.row != null ? (
        <a href={viewer + active.row} target="_blank" rel="noreferrer">
          View research source ↗
        </a>
      ) : (
        <a href={media(active, "download")} download>
          <Download />
          Download original
        </a>
      )}
      {stats.image && active.width ? (
        <button onClick={() => byImage(active)}>
          <ScanSearch />
          Find similar images
        </button>
      ) : (
        <button
          onClick={() => {
            go("Design Library");

            cat(active.category);
          }}
        >
          Browse {groupName(active.category)}
        </button>
      )}
    </div>
  );
  const inspector = active && right && (
    <aside className="inspector">
      <div className="bar">
        <small>INSPECTOR</small>
        <Icon label="Close inspector" onClick={() => panel(false)}>
          <X />
        </Icon>
      </div>
      <button
        className="detailImage"
        onClick={() => {
          view([active]);
          show("viewer");
        }}
      >
        <ImageView item={active} />
      </button>
      <h2>{title(active)}</h2>
      <p>
        {active.row != null ? "Indexed keywords · " : ""}
        {active.description}
      </p>
      <label>
        Personal tags · this browser
        <input
          aria-label="Personal tags"
          value={tags[active.id] || ""}
          placeholder="Facade, material, project…"
          maxLength={160}
          onChange={(e) => tag({ ...tags, [active.id]: e.target.value })}
        />
      </label>
      <dl>
        {Object.entries({
          File: active.name,
          Category: groupName(active.category),
          Format: active.format,
          View: active.view,
          Dimensions: active.width
            ? active.width + " × " + active.height + " px"
            : "",
          Size: fmtBytes(active),
          Source:
            active.row != null
              ? "MIT Indoor Scenes · Research only"
              : active.origin,
        })
          .filter(([, v]) => v)
          .map(([k, v]) => (
            <React.Fragment key={k}>
              <dt>{k}</dt>
              <dd>{v}</dd>
            </React.Fragment>
          ))}
      </dl>
      {(active.evidence || active.score > 0) && (
        <details open>
          <summary>Why this result?</summary>
          {active.evidence ? (
            <>
              {Object.entries(active.evidence).map(([k, v]) => (
                <p key={k}>
                  {
                    {
                      bm25: "BM25 · lower is better",
                      clip: "CLIP cosine",
                      rank: "Ranking score",
                    }[k]
                  }{" "}
                  <b>{v.toFixed(6)}</b>
                </p>
              ))}
              <p>
                Rank uses the available cosine and weighted keyword matches,
                including phrase bonuses. Scores are not probabilities.
              </p>
            </>
          ) : (
            <p>
              {active.score} query terms matched the file name, category or
              source keywords.
            </p>
          )}
        </details>
      )}
      {actions}
      {items.some(
        (i) => i.id !== active.id && i.category === active.category,
      ) && (
        <>
          <h3>Related on this page</h3>
          {items
            .filter((i) => i.id !== active.id && i.category === active.category)
            .slice(0, 3)
            .map((i) => (
              <button className="related" key={i.id} onClick={() => select(i)}>
                <ImageView item={i} />
                {i.name}
              </button>
            ))}
        </>
      )}
    </aside>
  );
  const status = (
    <div className="bar">
      <span className="dot" />
      <small>{stats.count.toLocaleString("en-US")} INDEXED RECORDS</small>
    </div>
  );
  const commands = pages.filter(([s]) =>
    s.toLowerCase().includes(command.toLowerCase()),
  );
  const auth = hosted && <a href="/account">Account ↗</a>;
  const upload = (
    <button className="border" onClick={() => go("Upload Assets")}>
      <Upload />
      Upload a Design
    </button>
  );
  const gallery = busy ? (
    <div className="gallery" role="status" aria-label="Loading designs">
      {[1, 2, 3, 4].map((n) => (
        <div key={n} className="skeleton" />
      ))}
    </div>
  ) : items.length ? (
    <div
      className={"gallery " + (home ? "grid" : style)}
      style={{ "--size": size + "px" }}
    >
      {(home ? items.slice(0, hosted ? 8 : 4) : items).map(card)}
    </div>
  ) : (
    <p>
      No matching designs.{" "}
      {local
        ? "Add assets from the library."
        : "Try a different phrase or clear filters."}
    </p>
  );
  return (
    <div className="studioWhite">
      <input
        ref={file}
        hidden
        type="file"
        accept="image/png,image/jpeg,image/webp"
        onChange={(e) => {
          byImage(e.target.files[0]);
          e.target.value = "";
        }}
      />
      {home ? (
        <>
          <header>
            {brand}
            <nav>
              <button onClick={() => go("Design Library")}>Library</button>
              <a href="#pipeline">Architecture</a>
              <a href="#formats">Formats</a>
              {auth}
            </nav>
            <button className="border" onClick={() => go("AI Search")}>
              Open studio <ArrowUpRight />
            </button>
          </header>
          <main className="landing">
            {hosted ? (
              <section className="discover">
                <small className="tag">DESIGN MANAGEMENT LIBRARY</small>
                <h1>Explore interior spaces.</h1>
                <p>
                  {stats.count
                    ? stats.count.toLocaleString("en-US") +
                      " photographs across " +
                      stats.groups.length +
                      " categories"
                    : "Loading the research catalogue…"}{" "}
                  · MIT Indoor Scenes · Research use only
                </p>
                {bar}
                {msg}
                {suggestionsBar}
              </section>
            ) : (
              <>
                <section className="hero">
                  <div>
                    <small className="tag">
                      <span className="dot" /> DESIGN MANAGEMENT LIBRARY
                    </small>
                    <h1>
                      Every Design.
                      <br />
                      <em>Instantly Discoverable.</em>
                    </h1>
                    <p>
                      Discover, organize, and retrieve architectural designs,
                      engineering drawings, and creative assets through
                      intelligent multimodal AI search.
                    </p>
                    <div className="bar">
                      <button
                        className="solid"
                        onClick={() => go("Design Library")}
                      >
                        Explore Design Library <ArrowRight />
                      </button>
                      {upload}
                    </div>
                  </div>
                  <Blueprint />
                </section>
                <section className="demo">
                  <small>
                    SEARCH PREVIEW / {stats.semantic ? "HYBRID" : "KEYWORDS"}
                  </small>
                  {bar}
                  {msg}
                  {suggestionsBar}
                </section>
              </>
            )}
            <div className="bar">
              <h2>{hosted ? "Browse by space" : "Inside the library"}</h2>
              {hosted && <RetryPhotos />}
              {hosted ? (
                <button className="solid" onClick={() => go("Design Library")}>
                  Explore Design Library <ArrowRight />
                </button>
              ) : (
                status
              )}
            </div>
            {gallery}
            {hosted && (
              <div className="categoryIndex">
                <h2>All categories</h2>
                <div>
                  {stats.groups.map(({ category, n }) => (
                    <button
                      key={category}
                      onClick={() => {
                        go("Design Library");
                        cat(category);
                      }}
                    >
                      {groupName(category)}
                      <small>{n}</small>
                    </button>
                  ))}
                </div>
              </div>
            )}
            <section id="pipeline">
              <Pipeline stats={stats} />
            </section>
            <section id="formats">
              <small>FORMAT GUIDE / LOCAL STUDIO</small>
              <h2>Drawing sets, references and schedules</h2>
              <div className="formats">
                <div>
                  <Box />
                  <h3>Architectural review</h3>
                  <p>
                    Inspect PDF sheets and DXF model space. DWG previews require
                    LibreDWG. IFC is text only.
                  </p>
                </div>
                <div>
                  <ImagePlus />
                  <h3>Visual research</h3>
                  <p>
                    Find reference images with text or compare a JPEG, PNG or
                    WebP against locally embedded designs.
                  </p>
                </div>
                <div>
                  <Files />
                  <h3>Project coordination</h3>
                  <p>
                    Index CSV schedules, DOCX, text and ZIP packages. RVT, RFA,
                    SKP and 3DM rendering is unavailable.
                  </p>
                </div>
              </div>
            </section>
            <footer>
              © Arbaz · DML{" "}
              <a href="https://github.com/Arbaz-hai/design_management_library/issues">
                Report an issue ↗
              </a>
              {auth}
            </footer>
          </main>
          {inspector}
        </>
      ) : (
        <>
          <header>
            <Icon
              label="Toggle navigation"
              on={sidebar}
              onClick={() => expand(!sidebar)}
            >
              <PanelLeft />
            </Icon>
            {brand}
            <span className="route"> / {screen}</span>
            <button
              className="border command"
              aria-label="Command palette Ctrl K"
              onClick={() => {
                key("");
                show("commands");
              }}
            >
              <Search /> <kbd>Ctrl K</kbd>
            </button>
            {auth}
            <Icon
              label="Toggle inspector"
              disabled={!active}
              on={right}
              onClick={() => panel(!right)}
            >
              <PanelRight />
            </Icon>
          </header>
          <div className="workspace">
            {sidebar && (
              <aside className="rail">
                {pages.map(([s, I]) => (
                  <button
                    key={s}
                    aria-current={s === screen ? "page" : undefined}
                    onClick={() => go(s)}
                  >
                    <I />
                    {s}
                  </button>
                ))}
                <small>SAVED SEARCHES</small>
                {saved.map((t) => (
                  <button
                    key={t}
                    onClick={() => {
                      go("AI Search");
                      search(t);
                    }}
                  >
                    <Bookmark />
                    {t}
                  </button>
                ))}
                {status}
              </aside>
            )}
            <main className="desk">
              {screen === "Analytics" ? (
                <Analytics stats={stats} activity={activity} sets={sets} />
              ) : screen === "Indexing Status" ? (
                <>
                  <h1>Indexing status</h1>
                  {status}
                  <p>
                    {hosted
                      ? "MIT Indoor Scenes · Research only"
                      : stats.vectors.toLocaleString() + " stored vectors"}{" "}
                    ·{" "}
                    {hosted
                      ? stats.groups.length + " categories"
                      : stats.clusters.length + " visual clusters"}
                  </p>
                  <Pipeline stats={stats} />
                  {upload}
                </>
              ) : screen === "Settings" ? (
                <>
                  <h1>Settings</h1>
                  <p>White workspace · Always on</p>
                  {hosted && (
                    <label>
                      <input
                        type="checkbox"
                        checked={localVoice}
                        onChange={(e) => setLocalVoice(e.target.checked)}
                      />{" "}
                      Use on-device Whisper instead of browser speech
                      recognition
                    </label>
                  )}
                  <p>
                    Collections, recent asset metadata, favorites and searches
                    stay in this browser profile. Use a private profile for
                    confidential projects.
                  </p>
                  <button
                    className="border"
                    onClick={() => {
                      recall([]);
                      remember([]);
                      log([]);
                    }}
                  >
                    Clear history
                  </button>
                </>
              ) : (
                <>
                  <div className="bar">
                    <h1>{current?.name || screen}</h1>
                    {hosted && !local && status}
                  </div>
                  {screen === "Collections" && !current ? (
                    <>
                      <form
                        className="bar"
                        onSubmit={(e) => {
                          e.preventDefault();
                          addTo(name, []);
                        }}
                      >
                        <input
                          placeholder="Collection name"
                          aria-label="Collection name"
                          required
                          maxLength={60}
                          value={name}
                          onChange={(e) => rename(e.target.value)}
                        />
                        <button className="solid">Create collection</button>
                      </form>
                      <div className="gallery">
                        {sets.map((s) => (
                          <button
                            className="cover"
                            key={s.name}
                            onClick={() => {
                              openSet(s.name);
                              setPage(0);
                            }}
                          >
                            {s.items.length ? (
                              <ImageView item={s.items[0]} />
                            ) : (
                              <FolderOpen />
                            )}
                            {s.name} · {s.items.length}
                          </button>
                        ))}
                      </div>
                    </>
                  ) : (
                    <>
                      {!local && (
                        <>
                          {bar}
                          {screen === "AI Search" && !q && !ref && (
                            <>
                              {suggestionsBar}
                              <div className="chips">
                                <small>RECENT</small>
                                {history.slice(0, 5).map((t) => (
                                  <button key={t} onClick={() => search(t)}>
                                    {t}
                                  </button>
                                ))}
                              </div>
                            </>
                          )}
                          {research && (
                            <p>
                              MIT Indoor Scenes · Research only · Keywords and
                              previews from the{" "}
                              <a
                                href={viewer + 0}
                                target="_blank"
                                rel="noreferrer"
                              >
                                source dataset ↗
                              </a>
                            </p>
                          )}
                          {ref && <p>Reference · {ref.name}</p>}
                        </>
                      )}
                      {msg}
                      <div className="bar tools">
                        {!local && (
                          <>
                            {!research && !ref && (
                              <select
                                aria-label="Search mode"
                                value={stats.semantic ? mode : "keyword"}
                                onChange={(e) => {
                                  choose(e.target.value);
                                  setPage(0);
                                }}
                              >
                                <option
                                  disabled={!stats.semantic}
                                  value="hybrid"
                                >
                                  Hybrid
                                </option>
                                <option value="keyword">Keyword · BM25</option>
                                <option
                                  disabled={!stats.semantic}
                                  value="semantic"
                                >
                                  Semantic · CLIP
                                </option>
                              </select>
                            )}
                            <button
                              onClick={() => filter(!filters)}
                              aria-expanded={filters}
                            >
                              <SlidersHorizontal /> Filters
                              {category || fmt ? " •" : ""}
                            </button>
                            {q && (
                              <Icon
                                label="Save search"
                                on={saved.includes(q)}
                                onClick={() =>
                                  bookmark(
                                    saved.includes(q)
                                      ? saved.filter((t) => t !== q)
                                      : [q, ...saved],
                                  )
                                }
                              >
                                <Bookmark />
                              </Icon>
                            )}
                          </>
                        )}
                        {((!q && !ref) || research) && (
                          <select
                            aria-label="Sort designs"
                            value={sort}
                            onChange={(e) => {
                              order(e.target.value);
                              setPage(0);
                            }}
                          >
                            <option value="rank">Default order</option>
                            <option value="name">File name</option>
                            {!research && (
                              <option value="size">Largest first</option>
                            )}
                          </select>
                        )}
                        <div className="bar views">
                          {[
                            ["grid", LayoutGrid],
                            ["masonry", Columns3],
                            ["list", List],
                          ].map(([t, I]) => (
                            <Icon
                              key={t}
                              label={t + " view"}
                              on={style === t}
                              onClick={() => layout(t)}
                            >
                              <I />
                            </Icon>
                          ))}
                          {style !== "list" && (
                            <input
                              aria-label="Thumbnail size"
                              type="range"
                              min="160"
                              max="380"
                              value={size}
                              onChange={(e) => resize(+e.target.value)}
                            />
                          )}
                        </div>
                      </div>
                      {filters && !local && (
                        <div className="bar filters">
                          <select
                            aria-label="Category"
                            value={category}
                            onChange={(e) => {
                              cat(e.target.value);
                              setPage(0);
                            }}
                          >
                            <option value="">All categories</option>
                            {groups.map((g) => (
                              <option key={g.category} value={g.category}>
                                {groupName(g.category)} · {g.n}
                              </option>
                            ))}
                            {!research &&
                              stats.clusters.map((c) => (
                                <option key={c.id} value={"cluster:" + c.id}>
                                  {c.label} · {c.n}
                                </option>
                              ))}
                          </select>
                          {!research && (
                            <select
                              aria-label="Format"
                              value={fmt}
                              onChange={(e) => {
                                format(e.target.value);
                                setPage(0);
                              }}
                            >
                              <option value="">All formats</option>
                              {stats.formats.map((f) => (
                                <option key={f.format}>{f.format}</option>
                              ))}
                            </select>
                          )}
                          <button onClick={reset}>Reset all</button>
                        </div>
                      )}
                      {!busy && result.partial && (
                        <p role="status">
                          No record matched every word. Showing the closest
                          keyword matches.
                        </p>
                      )}
                      <div className="bar count">
                        {hosted && <RetryPhotos />}
                        <small role="status">
                          {busy
                            ? "SEARCHING…"
                            : result.total.toLocaleString("en-US") +
                              " " +
                              ((q || ref) && !research
                                ? "TOP RESULTS"
                                : "VIEWS") +
                              " / " +
                              result.method +
                              (result.ms != null
                                ? " / " + result.ms + " ms"
                                : "")}
                        </small>
                        {checked.length > 0 && (
                          <>
                            <button onClick={() => show("bulk")}>
                              Collect ({checked.length})
                            </button>
                            <button
                              disabled={checked.length !== 2}
                              onClick={() => {
                                view(checked);
                                show("viewer");
                              }}
                            >
                              Compare two
                            </button>
                            <button onClick={() => check([])}>Clear</button>
                          </>
                        )}
                      </div>
                      {gallery}
                      {result.total > 18 && (
                        <div className="bar pager">
                          <Icon
                            label="Previous page"
                            disabled={!page}
                            onClick={() => setPage(page - 1)}
                          >
                            <ChevronLeft />
                          </Icon>
                          {page + 1} / {Math.ceil(result.total / 18)}
                          <Icon
                            label="Next page"
                            disabled={(page + 1) * 18 >= result.total}
                            onClick={() => setPage(page + 1)}
                          >
                            <ChevronRight />
                          </Icon>
                        </div>
                      )}
                    </>
                  )}
                </>
              )}
            </main>
            {inspector}
          </div>
        </>
      )}

      {modal === "viewer" && <Viewer assets={zoom} close={close} />}
      {modal === "upload" && !hosted && (
        <UploadForm close={close} refresh={() => refresh((r) => r + 1)} />
      )}
      {modal === "upload" && hosted && (
        <Modal close={close}>
          <h2>Upload a design</h2>
          <p>
            This shared library is read-only. Keep project files private by
            running Studio on your own computer. Use Upload Assets there to
            import files.
          </p>
          <a href="https://github.com/Arbaz-hai/design_management_library">
            Local setup ↗
          </a>
        </Modal>
      )}
      {modal === "image" && (
        <Modal close={close}>
          <h2>Image similarity</h2>
          <p>
            This catalogue has no local image search model or indexed vectors.
            Use a model-enabled local library for reference search. No file was
            sent.
          </p>
        </Modal>
      )}
      {modal === "actions" && (
        <Modal close={close}>
          <h2>{active.name}</h2>
          {actions}
        </Modal>
      )}
      {["bulk", "single"].includes(modal) && (
        <Modal close={close}>
          <h2>Add to collection</h2>
          <div className="actions">
            {sets.map((s) => (
              <button
                key={s.name}
                onClick={() =>
                  addTo(s.name, modal === "bulk" ? checked : [active])
                }
              >
                {s.name}
              </button>
            ))}
          </div>
          <form
            className="bar"
            onSubmit={(e) => {
              e.preventDefault();
              addTo(name, modal === "bulk" ? checked : [active]);
            }}
          >
            <input
              aria-label="New collection"
              required
              maxLength={60}
              placeholder="New collection"
              value={name}
              onChange={(e) => rename(e.target.value)}
            />
            <button className="solid">Add</button>
          </form>
        </Modal>
      )}
      {modal === "commands" && (
        <Modal close={close}>
          <h2>Go to</h2>
          <input
            autoFocus
            aria-label="Find command"
            value={command}
            onChange={(e) => key(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && commands.length) go(commands[0][0]);
            }}
          />
          <div className="actions">
            {commands.map(([s, I]) => (
              <button key={s} onClick={() => go(s)}>
                <I />
                {s}
              </button>
            ))}
            {!commands.length && "No matching commands"}
          </div>
        </Modal>
      )}
    </div>
  );
}
createRoot(document.getElementById("root")).render(<App />);
