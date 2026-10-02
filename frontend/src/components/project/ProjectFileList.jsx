import { ChevronRight, FolderTree } from "lucide-react";
import { memo, useMemo, useState } from "react";

import CopyButton from "../ui/CopyButton";
import Tooltip from "../ui/Tooltip";

/**
 * Generated file list.
 *
 * Collapsed by default so a large project does not push the status
 * grid off screen, and fully copyable for the whole set.
 */
function ProjectFileList({ files, location }) {
    const [expanded, setExpanded] = useState(false);

    const visible = useMemo(
        () => (expanded ? files : files.slice(0, 8)),
        [expanded, files]
    );

    const hidden = files.length - visible.length;

    if (!files.length) {
        return (
            <section className="result-section">
                <h3 className="result-section-title">
                    Files created
                </h3>

                <p className="result-muted">
                    The backend reported no generated files for
                    this run.
                </p>
            </section>
        );
    }

    return (
        <section className="result-section">
            <div className="result-section-head">
                <h3 className="result-section-title">
                    Files created
                    <span className="result-count">
                        {files.length}
                    </span>
                </h3>

                <div className="result-section-actions">
                    <CopyButton
                        value={files.join("\n")}
                        label="Copy file list"
                        variant="quiet"
                    />

                    {files.length > 8 && (
                        <Tooltip
                            label={
                                expanded
                                    ? "Collapse file list"
                                    : `Show all ${files.length} files`
                            }
                        >
                            <button
                                type="button"
                                className="text-button"
                                onClick={() =>
                                    setExpanded((previous) => !previous)
                                }
                                aria-expanded={expanded}
                            >
                                <ChevronRight
                                    size={13}
                                    className={
                                        expanded
                                            ? "chevron-open"
                                            : undefined
                                    }
                                    aria-hidden="true"
                                />

                                {expanded
                                    ? "Show fewer"
                                    : `Show all ${files.length}`}
                            </button>
                        </Tooltip>
                    )}
                </div>
            </div>

            <ul className="file-list">
                {visible.map((file) => (
                    <li key={file} className="file-row">
                        <FolderTree
                            size={13}
                            className="file-icon"
                            aria-hidden="true"
                        />

                        <code className="file-path">{file}</code>
                    </li>
                ))}

                {hidden > 0 && (
                    <li className="file-row file-row-more">
                        + {hidden} more
                    </li>
                )}
            </ul>

            {location && (
                <p className="file-location">
                    <CopyButton
                        value={location}
                        label="Copy workspace path"
                        variant="quiet"
                    />

                    <code>{location}</code>
                </p>
            )}
        </section>
    );
}

export default memo(ProjectFileList);
