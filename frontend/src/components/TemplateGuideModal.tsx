import Sparkles from "lucide-react/dist/esm/icons/sparkles";
import X from "lucide-react/dist/esm/icons/x";
import { useEffect, useRef, useState } from "react";
import { useModalTransition } from "../anim/gsap";
import type { Template } from "../types";

type Props = {
  template?: Template;
  onClose: () => void;
  onApply: (text: string, template: Template) => void;
};

const TASK_MODE_LABELS: Record<string, string> = {
  chat: "普通对话",
  research: "开放讨论",
  synthesis: "收敛迭代",
  report: "研究报告",
  image: "图像生成"
};

export function TemplateGuideModal({ template, onClose, onApply }: Props) {
  const [text, setText] = useState("");
  const [showExample, setShowExample] = useState(false);
  const [shown, setShown] = useState<Template | undefined>(template);
  const backdropRef = useRef<HTMLDivElement | null>(null);
  // Keep the last template visible while the exit animation plays out.
  const shouldRender = useModalTransition(backdropRef, Boolean(template));

  useEffect(() => {
    if (template) {
      setShown(template);
      setText(template.guide?.input_template || template.example_input || "");
      setShowExample(false);
    }
  }, [template]);

  if (!shouldRender || !shown) {
    return null;
  }

  const active = shown;
  const guide = active.guide ?? {};
  const recommended = guide.recommended_task_mode;
  const recommendedLabel = recommended ? TASK_MODE_LABELS[recommended] ?? recommended : undefined;
  const hasExample = Boolean(active.example_input || active.example_output);

  return (
    <div className="modal-backdrop" role="presentation" ref={backdropRef} onMouseDown={(event) => event.target === event.currentTarget && onClose()}>
      <section className="template-guide-modal" role="dialog" aria-modal="true" aria-labelledby="template-guide-title">
        <header className="template-guide-header">
          <div className="template-guide-title">
            <span className="template-guide-icon" aria-hidden="true">
              <Sparkles size={17} />
            </span>
            <div>
              <h2 id="template-guide-title">{active.name}</h2>
              <p>{guide.summary || active.scenario}</p>
            </div>
          </div>
          <button className="icon-button small" type="button" aria-label="关闭模板导览" onClick={onClose}>
            <X size={15} aria-hidden="true" />
          </button>
        </header>

        <div className="template-guide-body">
          {recommendedLabel ? (
            <div className="template-guide-recommend">
              <span>推荐模式</span>
              <strong>{recommendedLabel}</strong>
              <small>插入时会自动切换</small>
            </div>
          ) : null}

          <div className="template-guide-columns">
            {guide.steps?.length ? (
              <div className="template-guide-block">
                <h3>模型会帮你做</h3>
                <ol>
                  {guide.steps.map((step, index) => (
                    <li key={index}>{step}</li>
                  ))}
                </ol>
              </div>
            ) : null}
            {guide.inputs?.length ? (
              <div className="template-guide-block">
                <h3>你需要提供</h3>
                <ul>
                  {guide.inputs.map((item, index) => (
                    <li key={index}>{item}</li>
                  ))}
                </ul>
              </div>
            ) : null}
          </div>

          <label className="template-guide-field" htmlFor="template-guide-input">
            <span>填写要点（会插入到输入框，可继续编辑）</span>
            <textarea
              id="template-guide-input"
              value={text}
              rows={9}
              onChange={(event) => setText(event.target.value)}
              placeholder="按上面的结构填写你的内容…"
            />
          </label>

          {guide.tips?.length ? (
            <p className="template-guide-tips">提示：{guide.tips.join("；")}</p>
          ) : null}

          {hasExample ? (
            <div className="template-guide-example">
              <button type="button" className="text-button compact" onClick={() => setShowExample((current) => !current)}>
                {showExample ? "收起示例" : "查看一个示例"}
              </button>
              {showExample ? (
                <div className="template-guide-example-body">
                  {active.example_input ? (
                    <div>
                      <h4>示例输入</h4>
                      <pre>{active.example_input}</pre>
                      <button type="button" className="text-button compact" onClick={() => setText(active.example_input || "")}>
                        用示例填充
                      </button>
                    </div>
                  ) : null}
                  {active.example_output ? (
                    <div>
                      <h4>示例输出</h4>
                      <pre>{active.example_output}</pre>
                    </div>
                  ) : null}
                </div>
              ) : null}
            </div>
          ) : null}
        </div>

        <footer className="template-guide-footer">
          <button type="button" className="text-button" onClick={onClose}>
            取消
          </button>
          <button
            type="button"
            className="primary-action"
            onClick={() => onApply(text.trim(), active)}
            disabled={text.trim().length === 0}
          >
            <Sparkles size={15} aria-hidden="true" />
            插入并开始
          </button>
        </footer>
      </section>
    </div>
  );
}
