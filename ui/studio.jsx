import React, { useEffect, useRef, useState } from 'react'
import { createRoot } from 'react-dom/client'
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
} from 'lucide-react'
import './studio.css'

const endpoint = '/library'
const media = (item, type) => endpoint + '/assets/' + item.id + '/' + type
const groupName = (name) =>
  ({
    Livingroom: 'Living room',
    Grocerystore: 'Grocery store',
    Waitingroom: 'Waiting room',
    Trainstation: 'Train station',
    Laboratorywet: 'Wet laboratory',
    Kindergarden: 'Kindergarten',
    Prisoncell: 'Prison cell',
    Dentaloffice: 'Dental office',
  })[name] || name
async function api(path, options) {
  const r = await fetch(endpoint + path, options)
  const data = await r.json()
  if (!r.ok) throw Error(data.detail || 'The request failed.')
  return data
}

function Modal({ close, children }) {
  const ref = useRef(null)
  useEffect(() => {
    const el = ref.current
    el.showModal()
    return () => el.close()
  }, [])
  return (
    <dialog
      ref={ref}
      onCancel={(e) => {
        e.preventDefault()
        close()
      }}
      onClick={(e) => {
        if (e.target === ref.current) close()
      }}
    >
      <div className="modalInner">
        <button className="close icon" aria-label="Close" onClick={close}>
          <X />
        </button>
        {children}
      </div>
    </dialog>
  )
}
function ImageView({ item }) {
  return item.width ? (
    <img loading="lazy" src={media(item, 'preview')} alt={item.title} />
  ) : (
    <div className="paper">
      <FileText size={46} />
    </div>
  )
}
function Details({ item, close }) {
  return (
    <Modal close={close}>
      <div className="detailImage">
        <ImageView item={item} />
      </div>
      <div className="details">
        <small>{groupName(item.category)}</small>
        <h2>{groupName(item.title.replace('Interior · ', ''))}</h2>
        <p>{item.description}</p>
        <dl>
          {Object.entries({
            'Original file': item.name,
            View: item.view,
            Format: item.format,
            Dimensions: item.width
              ? item.width + ' × ' + item.height + ' px'
              : '',
            Source: item.origin,
            Size: Math.ceil(item.bytes / 1024).toLocaleString() + ' KB',
          })
            .filter(([, v]) => v)
            .map(([k, v]) => (
              <React.Fragment key={k}>
                <dt>{k}</dt>
                <dd>{v}</dd>
              </React.Fragment>
            ))}
        </dl>
        <a className="solid" href={media(item, 'download')} download>
          <Download size={16} /> Download original
        </a>
      </div>
    </Modal>
  )
}
function UploadForm({ close, refresh }) {
  const [files, setFiles] = useState([]),
    [log, setLog] = useState([]),
    [busy, setBusy] = useState(false)
  const input = useRef(null)
  async function run() {
    setBusy(true)
    setLog([])
    for (const file of files) {
      try {
        const body = new FormData()
        body.append('file', file)
        const data = await api('/upload', { method: 'POST', body })
        setLog((old) => [
          ...old,
          file.name +
            ' — ' +
            data.indexed +
            ' indexed. ' +
            data.issues.join(' '),
        ])
      } catch (e) {
        setLog((old) => [...old, file.name + ' — ' + e.message])
      }
    }
    setBusy(false)
    setFiles([])
    refresh()
  }
  return (
    <Modal
      close={() => {
        if (!busy) close()
      }}
    >
      <div className="details">
        <small>Library intake</small>
        <h2>Import files</h2>
        <p>
          Upload images, ZIP archives, DWG or DXF drawings, PDFs, DOCX
          documents, and CSV schedules.
        </p>
        <button
          className="drop"
          disabled={busy}
          onClick={() => input.current.click()}
          onDragOver={(e) => e.preventDefault()}
          onDrop={(e) => {
            e.preventDefault()
            if (!busy) setFiles(Array.from(e.dataTransfer.files))
          }}
        >
          <Upload />
          <strong>
            {files.length
              ? files.length + ' selected'
              : 'Choose files or drop them here'}
          </strong>
          <span>Up to 100 MB per file</span>
        </button>
        <input
          type="file"
          hidden
          multiple
          ref={input}
          onChange={(e) => setFiles(Array.from(e.target.files))}
        />
        {files.length > 0 && <p>{files.map((f) => f.name).join(', ')}</p>}
        <button
          className="solid"
          disabled={busy || !files.length}
          onClick={run}
        >
          {busy ? <LoaderCircle className="spin" /> : <Plus size={16} />}{' '}
          {busy ? 'Processing files…' : 'Process files'}
        </button>
        <div role="status">
          {log.map((v, i) => (
            <p key={i}>{v}</p>
          ))}
        </div>
      </div>
    </Modal>
  )
}
function App() {
  const [summary, setSummary] = useState({ count: 0, groups: [] }),
    [items, setItems] = useState([]),
    [hero, setHero] = useState(null),
    [value, setValue] = useState(''),
    [q, setQ] = useState(''),
    [category, setCategory] = useState(''),
    [page, setPage] = useState(0),
    [revision, setRevision] = useState(0),
    [loading, setLoading] = useState(true),
    [error, setError] = useState(''),
    [active, setActive] = useState(null),
    [upload, setUpload] = useState(false),
    [voice, setVoice] = useState(''),
    [groupView, setGroupView] = useState(false)
  const recorder = useRef(null),
    timer = useRef(null)
  useEffect(() => {
    api('/summary')
      .then(setSummary)
      .catch((e) => setError(e.message))
    api('/feature')
      .then(setHero)
      .catch(() => {})
  }, [revision])
  useEffect(() => {
    let current = true
    setLoading(true)
    setError('')
    api(
      '/assets?' +
        new URLSearchParams({
          q,
          page,
          ...(category.startsWith('cluster:')
            ? { cluster: category.slice(8) }
            : { category }),
        }),
    )
      .then((data) => {
        if (current) setItems(data)
      })
      .catch((e) => {
        if (current) setError(e.message)
      })
      .finally(() => {
        if (current) setLoading(false)
      })
    return () => {
      current = false
    }
  }, [q, category, page, revision])
  function search(text) {
    setValue(text)
    setQ(text.trim())
    setPage(0)
    setGroupView(false)
  }
  function reset() {
    setCategory('')
    search('')
  }
  async function record() {
    if (recorder.current?.state === 'recording') {
      recorder.current.stop()
      return
    }
    if (window.DML_HOSTED) {
      const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition
      if (!Recognition) {
        setError('Voice search is unavailable in this browser. Type a search instead.')
        return
      }
      if (voice === 'recording') {
        recorder.current?.stop()
        return
      }
      try {
        const speech = new Recognition()
        recorder.current = speech
        speech.lang = 'en-IN'
        speech.onresult = event => search(event.results[0][0].transcript)
        speech.onerror = () => setError('Could not hear your search. Check microphone access or type a query.')
        speech.onend = () => { recorder.current = null; setVoice('') }
        setError('')
        speech.start()
        setVoice('recording')
      } catch (error) {
        setVoice('')
        setError(error.message)
      }
      return
    }
    let stream
    try {
      setVoice('requesting')
      stream = await navigator.mediaDevices.getUserMedia({ audio: true })
      const mic = new MediaRecorder(stream)
      recorder.current = mic
      const chunks = []
      setVoice('recording')
      mic.ondataavailable = (e) => chunks.push(e.data)
      mic.onstop = async () => {
        clearTimeout(timer.current)
        stream.getTracks().forEach((t) => t.stop())
        setVoice('transcribing')
        try {
          const body = new FormData()
          body.append(
            'file',
            new Blob(chunks, { type: mic.mimeType }),
            'command.webm',
          )
          const data = await api('/voice', { method: 'POST', body })
          if (data.text) search(data.text)
          else setError('No speech detected. Try recording again.')
        } catch (e) {
          setError(e.message)
        } finally {
          setVoice('')
        }
      }
      mic.start()
      timer.current = setTimeout(() => {
        if (mic.state === 'recording') mic.stop()
      }, 60000)
    } catch (e) {
      stream?.getTracks().forEach((t) => t.stop())
      setVoice('')
      setError(e.message)
    }
  }
  const clusters = summary.clusters || []
  const selectedCluster = clusters.find((c) => 'cluster:' + c.id === category)
  const selectedLabel = selectedCluster?.label || groupName(category)
  const count = selectedCluster
    ? selectedCluster.n
    : category
      ? summary.groups.find((g) => g.category === category)?.n || 0
      : summary.count
  return (
    <>
      <header>
        <div className="wrap nav">
          <button className="brand" onClick={reset}>
            <span className="mark">
              <Layers3 size={24} />
            </span>
            DML<span className="brandSub">Design Management Library</span>
          </button>
          <nav>
            <button className={!groupView ? 'selected' : ''} onClick={reset}>
              <LayoutGrid size={15} /> Library
            </button>
            <button
              className={groupView ? 'selected' : ''}
              onClick={() => setGroupView(true)}
            >
              <FolderOpen size={16} /> Groups
            </button>
          </nav>
          {!window.DML_HOSTED && <button className="solid import" onClick={() => setUpload(true)}>
            <Plus size={16} /> Import files
          </button>}
        </div>
      </header>
      <main className="wrap">
        <section className="hero">
          <div className="heroCopy">
            <small>
              <span className="line" /> Design collection
            </small>
            <h1>
              Architecture
              <br />
              <em>Library</em>
            </h1>
            <div className="stats">
              <span>{summary.count.toLocaleString()} assets</span>
              <i /> <span>{summary.groups.length} groups</span>
            </div>
          </div>
          {hero && (
            <button
              className="heroPhoto"
              onClick={() => setActive(hero)}
              aria-label="Preview featured interior"
            >
              <img src={media(hero, 'preview')} alt={hero.title} />
              <span>
                Featured interior <ArrowUpRight size={15} />
              </span>
            </button>
          )}
        </section>
        <section className="workspace">
          <div className="sectionTitle">
            <div>
              <small>Workspace</small>
              <h2>
                {groupView
                  ? 'Browse groups'
                  : q
                    ? 'Search results'
                    : 'Asset library'}
              </h2>
            </div>
            {!groupView && (
              <label className="filter">
                Group{' '}
                <select
                  value={category}
                  onChange={(e) => {
                    setCategory(e.target.value)
                    setPage(0)
                  }}
                >
                  <option value="">All groups</option>
                  <optgroup label="Room categories">
                    {summary.groups.map((g) => (
                      <option key={g.category} value={g.category}>
                        {groupName(g.category)}
                      </option>
                    ))}
                  </optgroup>
                  <optgroup label="Visual clusters">
                    {clusters.map((c) => (
                      <option key={c.id} value={'cluster:' + c.id}>
                        {c.label}
                      </option>
                    ))}
                  </optgroup>
                </select>
              </label>
            )}
          </div>
          {groupView ? (
            <>
              <h3>Room categories</h3>
              <div className="groups">
                {summary.groups.map((g) => (
                  <button
                    key={g.category}
                    onClick={() => {
                      setCategory(g.category)
                      search('')
                    }}
                  >
                    <FolderOpen />
                    <span>{groupName(g.category)}</span>
                    <b>{g.n}</b>
                  </button>
                ))}
              </div>
              <h3>Visual clusters</h3>
              <div className="groups">
                {clusters.map((c) => (
                  <button
                    key={c.id}
                    onClick={() => {
                      setCategory('cluster:' + c.id)
                      search('')
                    }}
                  >
                    <Layers3 />
                    <span>{c.label}</span>
                    <b>{c.n}</b>
                  </button>
                ))}
              </div>
            </>
          ) : (
            <>
              <form
                onSubmit={(e) => {
                  e.preventDefault()
                  search(value)
                }}
              >
                <Search size={20} />
                <input
                  aria-label="Search designs"
                  placeholder="Search rooms, objects, materials…"
                  value={value}
                  onChange={(e) => setValue(e.target.value)}
                />
                {value && (
                  <button
                    type="button"
                    className="icon"
                    aria-label="Clear search"
                    onClick={() => search('')}
                  >
                    <X size={16} />
                  </button>
                )}
                {<button
                  type="button"
                  className="icon"
                  aria-label={
                    voice === 'recording' ? 'Stop recording' : 'Voice search'
                  }
                  disabled={['transcribing', 'requesting'].includes(voice)}
                  onClick={record}
                >
                  {voice === 'recording' ? (
                    <Square size={17} />
                  ) : (
                    <Mic size={18} />
                  )}
                </button>}
                <button className="solid">Search</button>
              </form>
              <div className="resultLine" role="status">
                {voice === 'recording'
                  ? 'Listening… press stop to search'
                  : voice === 'transcribing'
                    ? 'Transcribing…'
                    : loading
                      ? 'Loading assets…'
                      : q
                        ? items.length + ' matches for “' + q + '”'
                        : count.toLocaleString() +
                          ' assets' +
                          (category
                            ? ' in ' + selectedLabel
                            : ' in the collection')}
              </div>
              {error && <p role="alert">{error}</p>}
              <div className="grid" aria-busy={loading}>
                {!loading &&
                  items.map((item) => (
                    <button
                      className="card"
                      key={item.id}
                      onClick={() => setActive(item)}
                    >
                      <div className="thumb">
                        <ImageView item={item} />
                        <span>{item.format}</span>
                      </div>
                      <div className="cardBody">
                        <small>
                          {item.title.startsWith('Interior')
                            ? 'Interior design'
                            : item.category}
                        </small>
                        <h3>
                          {groupName(item.category)}
                          <ArrowUpRight size={17} />
                        </h3>
                        <p>{item.name}</p>
                      </div>
                    </button>
                  ))}
              </div>
              {!loading && !items.length && !error && (
                <p>No matching assets. Try another room or object.</p>
              )}
              {!q && count > 18 && (
                <div className="pager">
                  <button disabled={!page} onClick={() => setPage(page - 1)}>
                    <ChevronLeft /> Previous
                  </button>
                  <span>
                    {page + 1} / {Math.ceil(count / 18)}
                  </span>
                  <button
                    disabled={(page + 1) * 18 >= count}
                    onClick={() => setPage(page + 1)}
                  >
                    Next <ChevronRight />
                  </button>
                </div>
              )}
            </>
          )}
        </section>
        <footer>{window.DML_HOSTED && <a href="/account">Account · </a>}<small>&copy; 2026 Arbaz · <a href="https://github.com/Arbaz-hai/design_management_library/issues">Report a library issue</a></small></footer>
      </main>
      {active && <Details item={active} close={() => setActive(null)} />}{' '}
      {upload && (
        <UploadForm
          close={() => setUpload(false)}
          refresh={() => setRevision((r) => r + 1)}
        />
      )}
    </>
  )
}
createRoot(document.getElementById('root')).render(<App />)
