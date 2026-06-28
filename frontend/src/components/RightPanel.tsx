import Activity from "lucide-react/dist/esm/icons/activity";
import Download from "lucide-react/dist/esm/icons/download";
import FileUp from "lucide-react/dist/esm/icons/file-up";
import FolderPlus from "lucide-react/dist/esm/icons/folder-plus";
import Logs from "lucide-react/dist/esm/icons/logs";
import PanelRightClose from "lucide-react/dist/esm/icons/panel-right-close";
import PanelRightOpen from "lucide-react/dist/esm/icons/panel-right-open";
import RefreshCw from "lucide-react/dist/esm/icons/refresh-cw";
import { memo, useCallback, useRef, useState, type ChangeEvent, type DragEvent } from "react";
import { outputDownloadUrl } from "../api/appApi";
import { SUPPORTED_UPLOAD_ACCEPT, SUPPORTED_UPLOAD_LABEL } from "../constants/uploads";
import type { DiagnosticStatus, FileQuality, FileRecord, LogPayload, ModelConfig, OutputFile, ProviderDiagnosticCheck, ProviderDiagnostics, TreeNode, Workspace } from "../types";
import { FileTree } from "./FileTree";

type Props = {
  isOpen: boolean;
  files: FileRecord[];
  selectedFileIds: Set<string>;
  activeModel?: ModelConfig;
  workspace?: Workspace;
  workspaces: Workspace[];
  workspacePath: string;
  tree?: TreeNode;
  previewTitle: string;
  previewContent: string;
  logs?: LogPayload;
  outputFiles: OutputFile[];
  providerDiagnostics?: ProviderDiagnostics;
  diagnosticsRunning: boolean;
  onToggleOpen: () => void;
  onWorkspacePathChange: (path: string) => void;
  onSelectWorkspace: (workspaceId: string) => void;
  onRefreshWorkspaceTree: () => void;
  onCreateWorkspace: () => void;
  onUpload: (file: File) => void;
  onParseFile: (fileId: string) => void;
  onPreviewFile: (fileId: string) => void;
  onToggleFile: (fileId: string) => void;
  onOpenWorkspaceFile: (relativePath: string) => void;
  onRefreshOutputs: () => void;
  onRunDiagnostics: () => void;
};

export const RightPanel = memo(function RightPanel({
  isOpen,
  files,
  selectedFileIds,
  activeModel,
  workspace,
  workspaces,
  workspacePath,
  tree,
  previewTitle,
  previewContent,
  logs,
  outputFiles,
  providerDiagnostics,
  diagnosticsRunning,
  onToggleOpen,
  onWorkspacePathChange,
  onSelectWorkspace,
  onRefreshWorkspaceTree,
  onCreateWorkspace,
  onUpload,
  onParseFile,
  onPreviewFile,
  onToggleFile,
  onOpenWorkspaceFile,
  onRefreshOutputs,
  onRunDiagnostics
}: Props) {
  const [isDraggingFiles, setIsDraggingFiles] = useState(false);
  const dragDepthRef = useRef(0);

  const uploadFiles = useCallback(
    (fileList: FileList | null | undefined) => {
      if (!fileList?.length) {
        return;
      }
      Array.from(fileList).forEach((file) => onUpload(file));
    },
    [onUpload]
  );

  const handleFileChange = useCallback(
    (event: ChangeEvent<HTMLInputElement>) => {
      uploadFiles(event.currentTarget.files);
      event.currentTarget.value = "";
    },
    [uploadFiles]
  );

  const handleDragEnter = useCallback((event: DragEvent<HTMLLabelElement>) => {
    if (!isFileDrag(event)) {
      return;
    }
    event.preventDefault();
    dragDepthRef.current += 1;
    setIsDraggingFiles(true);
  }, []);

  const handleDragOver = useCallback((event: DragEvent<HTMLLabelElement>) => {
    if (!isFileDrag(event)) {
      return;
    }
    event.preventDefault();
    event.dataTransfer.dropEffect = "copy";
    setIsDraggingFiles(true);
  }, []);

  const handleDragLeave = useCallback((event: DragEvent<HTMLLabelElement>) => {
    if (!isFileDrag(event)) {
      return;
    }
    event.preventDefault();
    dragDepthRef.current = Math.max(0, dragDepthRef.current - 1);
    if (dragDepthRef.current === 0) {
      setIsDraggingFiles(false);
    }
  }, []);

  const handleDrop = useCallback(
    (event: DragEvent<HTMLLabelElement>) => {
      if (!isFileDrag(event)) {
        return;
      }
      event.preventDefault();
      dragDepthRef.current = 0;
      setIsDraggingFiles(false);
      uploadFiles(event.dataTransfer.files);
    },
    [uploadFiles]
  );

  const diagnosticsSummary = providerDiagnostics?.summary;

  return (
    <aside className={isOpen ? "right-panel right-workbench is-open" : "right-panel right-workbench is-collapsed"} aria-label="文件与结果工作台">
      <div className="workbench-header">
        <button
          className="workbench-toggle"
          type="button"
          title={isOpen ? "收起工作台" : "展开工作台"}
          aria-label={isOpen ? "收起右侧工作台" : "展开右侧工作台"}
          aria-expanded={isOpen}
          aria-controls="right-workbench-content"
          onClick={onToggleOpen}
        >
          {isOpen ? <PanelRightClose size={17} aria-hidden="true" /> : <PanelRightOpen size={17} aria-hidden="true" />}
          <span className="workbench-copy">
            <strong>工作台</strong>
            <small>材料 · 能力 · 输出</small>
          </span>
        </button>
        {isOpen ? (
          <div className="workbench-status-strip" aria-label="工作台摘要">
            <span>{files.length} 材料</span>
            <span>{selectedFileIds.size} 引用</span>
            <span>{outputFiles.length} 输出</span>
          </div>
        ) : null}
      </div>
      {!isOpen ? (
        <div className="workbench-rail" aria-label="工作台摘要">
          <span className="workbench-rail-item" title={`材料 ${files.length}`}>
            <FileUp size={16} aria-hidden="true" />
            <strong>{files.length}</strong>
          </span>
          <span className="workbench-rail-item" title={`能力通过 ${diagnosticsSummary?.passed ?? 0}`}>
            <Activity size={16} aria-hidden="true" />
            <strong>{diagnosticsSummary?.passed ?? 0}</strong>
          </span>
          <span className="workbench-rail-item" title={`生成结果 ${outputFiles.length}`}>
            <Download size={16} aria-hidden="true" />
            <strong>{outputFiles.length}</strong>
          </span>
        </div>
      ) : null}
      <div id="right-workbench-content" className="right-panel-content" aria-hidden={!isOpen}>
      <section className="panel-section" aria-labelledby="upload-title">
        <div className="section-heading">
          <h2 id="upload-title">上传材料</h2>
          <FileUp size={15} aria-hidden="true" />
        </div>
        <label
          className={isDraggingFiles ? "upload-drop is-dragging" : "upload-drop"}
          onDragEnter={handleDragEnter}
          onDragOver={handleDragOver}
          onDragLeave={handleDragLeave}
          onDrop={handleDrop}
        >
          <span className="upload-kicker">{isDraggingFiles ? "释放上传" : "拖入或点击"}</span>
          <span>{SUPPORTED_UPLOAD_LABEL}</span>
          <input
            name="research-file"
            type="file"
            multiple
            accept={SUPPORTED_UPLOAD_ACCEPT}
            onChange={handleFileChange}
          />
        </label>
        <div className="capability-brief" aria-label="当前模型材料策略">
          <div>
            <span>材料策略</span>
            <strong>{capabilityStrategy(activeModel)}</strong>
          </div>
          <div className="capability-mini-list">
            {(activeModel?.capabilities?.badges ?? ["本地解析"]).slice(0, 4).map((badge) => (
              <span className="capability-pill compact" key={badge}>
                {badge}
              </span>
            ))}
          </div>
          <small>{capabilityHint(activeModel)}</small>
        </div>
        <div className="file-list">
          {files.length > 0 ? (
            files.map((file) => (
              <article className={selectedFileIds.has(file.file_id) ? "file-row is-selected" : "file-row"} key={file.file_id}>
                <label>
                  <input
                    type="checkbox"
                    checked={selectedFileIds.has(file.file_id)}
                    onChange={() => onToggleFile(file.file_id)}
                  />
                  <span>{file.file_name}</span>
                </label>
                <small>{statusLabel(file.parsed_status)}</small>
                <FileQualityInlineV2 quality={file.quality} />
                <div className="file-actions">
                  <button className="text-button compact" type="button" onClick={() => onParseFile(file.file_id)}>
                    解析
                  </button>
                  <button className="text-button compact" type="button" onClick={() => onPreviewFile(file.file_id)}>
                    预览
                  </button>
                </div>
              </article>
            ))
          ) : (
            <p className="empty-copy">还没有上传材料。</p>
          )}
        </div>
      </section>
      <section className="panel-section compact-panel diagnostic-panel" aria-labelledby="diagnostic-title">
        <div className="section-heading">
          <h2 id="diagnostic-title">能力检测</h2>
          <button className="icon-button small" type="button" aria-label="运行模型能力检测" onClick={onRunDiagnostics} disabled={diagnosticsRunning}>
            <Activity className={diagnosticsRunning ? "spin-icon" : undefined} size={14} aria-hidden="true" />
          </button>
        </div>
        <DiagnosticSummary diagnostics={providerDiagnostics} />
        <DiagnosticModelCard diagnostics={providerDiagnostics} activeModel={activeModel} running={diagnosticsRunning} />
      </section>
      <section className="panel-section" aria-labelledby="workspace-bind-title">
        <div className="section-heading">
          <h2 id="workspace-bind-title">本地工作区</h2>
          <button className="icon-button small" type="button" aria-label="刷新工作区文件树" onClick={onRefreshWorkspaceTree} disabled={!workspace}>
            <RefreshCw size={14} aria-hidden="true" />
          </button>
        </div>
        {workspaces.length ? (
          <label className="input-label" htmlFor="workspace-select">
            当前目录
          </label>
        ) : null}
        {workspaces.length ? (
          <select
            id="workspace-select"
            className="workspace-select"
            value={workspace?.workspace_id ?? ""}
            onChange={(event) => onSelectWorkspace(event.target.value)}
          >
            {workspaces.map((item) => (
              <option key={item.workspace_id} value={item.workspace_id}>
                {item.name}
              </option>
            ))}
          </select>
        ) : null}
        <label className="input-label" htmlFor="workspace-path">
          授权目录路径
        </label>
        <div className="workspace-bind-row">
          <input
            id="workspace-path"
            name="workspace-path"
            value={workspacePath}
            placeholder="F:\\research\\project"
            autoComplete="off"
            onChange={(event) => onWorkspacePathChange(event.target.value)}
          />
          <button className="text-button compact" type="button" onClick={onCreateWorkspace}>
            <FolderPlus size={13} aria-hidden="true" />
            绑定
          </button>
        </div>
        <p className="path-note">{workspace ? `${workspace.name} · ${workspace.root_path}` : "默认只读，禁止路径逃逸。"}</p>
        <FileTree node={tree} onOpenFile={onOpenWorkspaceFile} />
      </section>
      <section className="panel-section preview-section" aria-labelledby="preview-title">
        <div className="section-heading">
          <h2 id="preview-title">{previewTitle || "内容预览"}</h2>
        </div>
        <pre className="preview-box">{previewContent || "选择文件后在这里查看文本片段。"}</pre>
      </section>
      <section className="panel-section compact-panel" aria-labelledby="outputs-title">
        <div className="section-heading">
          <h2 id="outputs-title">生成结果</h2>
          <button className="icon-button small" type="button" aria-label="刷新生成结果" onClick={onRefreshOutputs}>
            <RefreshCw size={14} aria-hidden="true" />
          </button>
        </div>
        <div className="output-list" aria-live="polite">
          {outputFiles.length ? (
            outputFiles.slice(0, 8).map((file) => {
              const href = outputDownloadUrl(file.relative_path);
              const isImage = isImageOutput(file);
              return (
                <a className="output-row" href={href} download key={file.output_id}>
                  <span className={isImage ? "output-icon has-preview" : "output-icon"}>
                    {isImage ? <img src={href} alt="" loading="lazy" /> : <Download size={14} aria-hidden="true" />}
                  </span>
                  <span className="output-main">
                    <strong>{file.file_name}</strong>
                  <small>{`${file.file_type.toUpperCase()} · ${formatBytes(file.file_size)}`}</small>
                  </span>
                </a>
              );
            })
          ) : (
            <p className="empty-copy">暂无生成文件。</p>
          )}
        </div>
      </section>
      <section className="panel-section compact-panel" aria-labelledby="logs-title">
        <div className="section-heading">
          <h2 id="logs-title">过程日志</h2>
          <Logs size={15} aria-hidden="true" />
        </div>
        <div className="log-list" aria-live="polite">
          {logs?.tool_calls.length ? (
            logs.tool_calls.slice(0, 5).map((log) => (
              <div className="log-row" key={log.tool_call_id}>
                <span>{log.tool_name}</span>
                <small>{log.status}</small>
              </div>
            ))
          ) : (
            <p className="empty-copy">暂无工具调用。</p>
          )}
        </div>
      </section>
      </div>
    </aside>
  );
});

function FileQualityInlineV2({ quality }: { quality?: FileQuality | null }) {
  if (!quality) {
    return null;
  }
  const warning = quality.warnings?.[0];
  return (
    <div className={`file-quality-inline quality-${quality.quality_level}`} title={warning || quality.parser}>
      <span>{qualityLabel(quality.quality_level)}</span>
      <small>{quality.chunk_count} chunks</small>
      <small>{formatCompactNumber(quality.character_count)} chars</small>
      {quality.page_count ? <small>{quality.page_count} pages</small> : null}
      {quality.ocr_used ? <strong>OCR</strong> : null}
      {quality.likely_scanned ? <strong>SCAN</strong> : null}
      {quality.needs_ocr ? <strong>{quality.ocr_available ? "OCR READY" : "NEED OCR"}</strong> : null}
    </div>
  );
}

function DiagnosticSummary({ diagnostics }: { diagnostics?: ProviderDiagnostics }) {
  const summary = diagnostics?.summary;
  return (
    <div className="diagnostic-summary">
      <span className="diagnostic-summary-item passed">{summary?.passed ?? 0} 通过</span>
      <span className="diagnostic-summary-item ready">{summary?.ready ?? 0} 就绪</span>
      <span className="diagnostic-summary-item failed">{summary?.failed ?? 0} 失败</span>
      <span className="diagnostic-summary-item skipped">{summary?.skipped ?? 0} 跳过</span>
    </div>
  );
}

function DiagnosticModelCard({
  diagnostics,
  activeModel,
  running
}: {
  diagnostics?: ProviderDiagnostics;
  activeModel?: ModelConfig;
  running: boolean;
}) {
  const result = diagnostics?.results.find((item) => item.model_id === activeModel?.model_id) ?? diagnostics?.results[0];
  if (!result) {
    return <p className="empty-copy">暂无检测快照。</p>;
  }
  return (
    <article className="diagnostic-card">
      <div className="diagnostic-card-head">
        <div>
          <strong>{result.display_name}</strong>
          <small>{result.provider} / {result.model_name}</small>
        </div>
        <span className={`diagnostic-status ${result.overall_status}`}>{diagnosticStatusLabel(result.overall_status)}</span>
      </div>
      <div className="diagnostic-check-list" aria-live="polite">
        {result.checks.map((check) => (
          <DiagnosticCheckRow check={check} key={check.key} />
        ))}
      </div>
      <small className="diagnostic-timestamp">
        {running ? "检测中..." : diagnostics?.live_checks ? "已执行真实连接检测" : "当前为非实时快照"}
      </small>
    </article>
  );
}

function DiagnosticCheckRow({ check }: { check: ProviderDiagnosticCheck }) {
  return (
    <div className="diagnostic-check-row">
      <span className={`diagnostic-dot ${check.status}`} aria-hidden="true" />
      <div>
        <strong>{check.label}</strong>
        <small>{check.detail}{check.duration_ms ? ` / ${check.duration_ms}ms` : ""}</small>
      </div>
    </div>
  );
}

function statusLabel(status: string) {
  if (status === "done") {
    return "已解析";
  }
  if (status === "failed") {
    return "解析失败";
  }
  if (status === "parsing") {
    return "解析中";
  }
  return "待解析";
}

function qualityLabel(level: string) {
  if (level === "good") {
    return "质量好";
  }
  if (level === "partial") {
    return "部分解析";
  }
  if (level === "poor") {
    return "文本很少";
  }
  if (level === "failed") {
    return "解析失败";
  }
  if (level === "pending") {
    return "待解析";
  }
  return level;
}

function diagnosticStatusLabel(status: DiagnosticStatus) {
  if (status === "passed") {
    return "通过";
  }
  if (status === "ready") {
    return "就绪";
  }
  if (status === "failed") {
    return "失败";
  }
  return "跳过";
}

function formatCompactNumber(value: number) {
  if (value < 1000) {
    return `${value}`;
  }
  if (value < 10000) {
    return `${(value / 1000).toFixed(1)}k`;
  }
  return `${Math.round(value / 1000)}k`;
}

function formatBytes(size: number) {
  if (size < 1024) {
    return `${size} B`;
  }
  if (size < 1024 * 1024) {
    return `${(size / 1024).toFixed(1)} KB`;
  }
  return `${(size / 1024 / 1024).toFixed(1)} MB`;
}

function isImageOutput(file: OutputFile) {
  return ["png", "jpg", "jpeg", "webp", "gif"].includes(file.file_type.toLowerCase());
}

function capabilityStrategy(model?: ModelConfig) {
  if (!model?.capabilities) {
    return "本地解析上下文";
  }
  return model.capabilities.input.native_file_api ? "原生候选 + 本地兜底" : "本地解析上下文";
}

function capabilityHint(model?: ModelConfig) {
  const capabilities = model?.capabilities;
  if (!capabilities) {
    return "上传后会先在本地解析，再随消息进入上下文。";
  }
  if (capabilities.input.native_file_api) {
    const extensions = capabilities.input.direct_extensions.slice(0, 6).map((item) => item.toUpperCase()).join(" / ");
    return extensions ? `可原生候选：${extensions}；其余文件走本地解析。` : "该模型有原生文件入口；当前格式会按能力矩阵选择。";
  }
  return "该模型当前以本地解析和附件清单为主，适合文本、表格、论文和代码材料。";
}

function isFileDrag(event: DragEvent<HTMLElement>) {
  return Array.from(event.dataTransfer.types).includes("Files");
}
