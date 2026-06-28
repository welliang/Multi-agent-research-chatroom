import ChevronRight from "lucide-react/dist/esm/icons/chevron-right";
import FileText from "lucide-react/dist/esm/icons/file-text";
import Folder from "lucide-react/dist/esm/icons/folder";
import { useState, type CSSProperties } from "react";
import type { TreeNode } from "../types";

type Props = {
  node?: TreeNode;
  onOpenFile: (relativePath: string) => void;
};

export function FileTree({ node, onOpenFile }: Props) {
  if (!node) {
    return <p className="empty-copy">绑定工作区后显示文件树。</p>;
  }
  return (
    <div className="file-tree">
      <TreeNodeView node={node} level={0} onOpenFile={onOpenFile} />
    </div>
  );
}

function TreeNodeView({ node, level, onOpenFile }: { node: TreeNode; level: number; onOpenFile: (relativePath: string) => void }) {
  const isDir = node.type === "dir";
  const [open, setOpen] = useState(true);
  const hasChildren = Boolean(isDir && node.children && node.children.length);
  const rowStyle = { paddingLeft: `${level * 14}px` } as CSSProperties;
  const childStyle = { "--tree-indent": `${level * 14 + 13}px` } as CSSProperties;

  return (
    <div className="tree-node">
      <button
        className={`tree-row${isDir ? " is-dir" : ""}${hasChildren && open ? " is-open" : ""}`}
        type="button"
        style={rowStyle}
        aria-expanded={hasChildren ? open : undefined}
        onClick={() => {
          if (isDir) {
            setOpen((current) => !current);
          } else {
            onOpenFile(node.relative_path);
          }
        }}
      >
        {isDir ? (
          <ChevronRight className="tree-chevron" size={13} aria-hidden="true" />
        ) : (
          <span className="tree-spacer" aria-hidden="true" />
        )}
        {isDir ? <Folder size={14} aria-hidden="true" /> : <FileText size={14} aria-hidden="true" />}
        <span>{node.name}</span>
      </button>
      {hasChildren && open ? (
        <div className="tree-children" style={childStyle}>
          {node.children!.map((child) => (
            <TreeNodeView key={child.relative_path || child.name} node={child} level={level + 1} onOpenFile={onOpenFile} />
          ))}
        </div>
      ) : null}
    </div>
  );
}
