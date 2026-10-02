import { useId, useMemo, useState } from "react";

import {
    AlertTriangle,
    CheckCircle2,
    ChevronDown,
    ChevronRight,
    CircleSlash,
    ExternalLink,
    Hammer,
    HelpCircle,
    Terminal,
    XCircle,
} from "lucide-react";

import StatusBadge from "../ui/StatusBadge";
import CopyButton from "../ui/CopyButton";
import ProjectFileList from "./ProjectFileList";
import { VERDICT } from "../../lib/project";

/**
 * Result card for one finished LoqAI run.
 *
 * Every value shown here comes from the backend's completion frame.
 * The card never derives an outcome: a `verdict` of UNKNOWN is
 * rendered as "not reported" rather than as a pass, and a build that
 * was never executed is never presented as a successful build.
 *
 * `project` is the output of `normaliseProject`, which is where the
 * backend's raw fields are mapped to explicit verdicts.
 */

// ---------------------------------------------------------------------------

const VERDICT_ICON = {
    [VERDICT.PASS]: CheckCircle2,
    [VERDICT.FAIL]: XCircle,
    [VERDICT.PENDING]: AlertTriangle,
    [VERDICT.UNKNOWN]: HelpCircle,
    [VERDICT.SKIPPED]: CircleSlash,
};

// ---------------------------------------------------------------------------

function VerdictIcon({ verdict }) {
    const Icon = VERDICT_ICON[verdict] || HelpCircle;

    return <Icon size={15} aria-hidden="true" />;
}

/**
 * A single labelled status row.
 *
 * `tone` maps the verdict onto StatusBadge so colour, icon and wording
 * always agree; the copy is never chosen independently of the verdict.
 */
function StatusRow({ label, verdict, tone, detail, children }) {
    return (
        <div className="prc-status">
            <div className="prc-status-head">
                <span className="prc-status-label">
                    <VerdictIcon verdict={verdict} />
                    {label}
                </span>

                <StatusBadge verdict={verdict} tone={tone} />
            </div>

            {detail ? (
                <p className="prc-status-detail">{detail}</p>
            ) : null}

            {children}
        </div>
    );
}

/**
 * A command the backend reported, with a copy control.
 */
function CommandRow({ label, command, hint }) {
    if (!command) {
        return null;
    }

    return (
        <div className="prc-command">
            <div className="prc-command-head">
                <span className="prc-command-label">{label}</span>

                <CopyButton value={command} label={`Copy ${label}`} />
            </div>

            <code className="prc-command-value">{command}</code>

            {hint ? <p className="prc-command-hint">{hint}</p> : null}
        </div>
    );
}

// ---------------------------------------------------------------------------

export default function ProjectResultCard({ project, elapsed }) {
    const [showErrors, setShowErrors] = useState(false);

    const errorsId = useId();

    const hasErrors = project.errors.length > 0;

    // Failures a later attempt repaired: real history, no longer
    // outstanding, so they are never mixed in with current errors.
    const resolvedErrors = project.errorHistory.filter(
        (message) => !project.errors.includes(message)
    );

    const summary = useMemo(() => {
        if (project.success) {
            return "The backend reported this project as successful.";
        }

        return "The backend reported this project as unsuccessful.";
    }, [project.success]);

    return (
        <section
            className={`prc prc--${project.success ? "ok" : "failed"}`}
            aria-label="Project result"
        >
            {/* ------------------------------------------------- */}
            {/* Header */}
            {/* ------------------------------------------------- */}

            <header className="prc-head">
                <div className="prc-head-main">
                    <h3 className="prc-title">{project.name}</h3>

                    {project.description ? (
                        <p className="prc-description">
                            {project.description}
                        </p>
                    ) : null}
                </div>

                <div className="prc-verdict">
                    <StatusBadge
                        verdict={
                            project.success
                                ? VERDICT.PASS
                                : VERDICT.FAIL
                        }
                        label={
                            project.success ? "Succeeded" : "Failed"
                        }
                    />
                </div>
            </header>

            <p className="prc-summary">{summary}</p>

            {/* ------------------------------------------------- */}
            {/* Location */}
            {/* ------------------------------------------------- */}

            {project.location ? (
                <div className="prc-location">
                    <div className="prc-location-head">
                        <span className="prc-field-label">
                            Workspace location
                        </span>

                        <CopyButton
                            value={project.location}
                            label="Copy workspace path"
                        />
                    </div>

                    <code className="prc-path">
                        {project.location}
                    </code>
                </div>
            ) : null}

            {/* ------------------------------------------------- */}
            {/* Technologies */}
            {/* ------------------------------------------------- */}

            {project.technologies.length > 0 ? (
                <div className="prc-tags" role="list">
                    {project.technologies.map((tech) => (
                        <span
                            key={tech}
                            className="prc-tag"
                            role="listitem"
                        >
                            {tech}
                        </span>
                    ))}
                </div>
            ) : null}

            {/* ------------------------------------------------- */}
            {/* Statuses */}
            {/* ------------------------------------------------- */}

            <div className="prc-statuses">
                <StatusRow
                    label="Build"
                    verdict={project.build.verdict}
                    tone={
                        project.build.verdict === VERDICT.FAIL
                            ? "danger"
                            : "accent"
                    }
                    detail={
                        project.build.verdict === VERDICT.UNKNOWN
                            ? "The backend did not report a build result."
                            : project.build.exitCode !== null
                              ? `Exit code ${project.build.exitCode}.`
                              : null
                    }
                />

                {/* The development launch is deliberately a separate
                    row: a dev server starting is never a build. */}
                <StatusRow
                    label="Run"
                    verdict={project.run.verdict}
                    tone={
                        project.run.verdict === VERDICT.FAIL
                            ? "danger"
                            : project.run.verdict === VERDICT.PASS
                              ? "success"
                              : "neutral"
                    }
                    detail={
                        project.run.isDevServer
                            ? "Development server command."
                            : null
                    }
                />

                <StatusRow
                    label="Validation"
                    verdict={project.validation.verdict}
                    tone={
                        project.validation.verdict === VERDICT.FAIL
                            ? "danger"
                            : "success"
                    }
                />

                {/* No configured suite renders as "skipped", never as a
                    green test result. */}
                <StatusRow
                    label="Tests"
                    verdict={project.tests.verdict}
                    tone={
                        project.tests.verdict === VERDICT.FAIL
                            ? "danger"
                            : project.tests.verdict === VERDICT.PASS
                              ? "success"
                              : "neutral"
                    }
                    detail={
                        project.tests.status === "not_available"
                            ? "No automated tests configured"
                            : project.tests.status === "not_run"
                              ? project.tests.reason ||
                                "A test runner exists but no tests ran"
                              : project.tests.reason ||
                                `${project.tests.count} test${
                                    project.tests.count === 1 ? "" : "s"
                                }`
                    }
                />

                <StatusRow
                    label="Review"
                    verdict={project.review.verdict}
                    tone={
                        project.review.verdict === VERDICT.FAIL
                            ? "danger"
                            : project.review.verdict === VERDICT.PASS
                              ? "success"
                              : "neutral"
                    }
                    detail={project.review.detail}
                />
            </div>

            {/* ------------------------------------------------- */}
            {/* Commands: build and run kept apart */}
            {/* ------------------------------------------------- */}

            {project.build.command || project.run.command ? (
                <div className="prc-commands">
                    <span className="prc-section-label">Commands</span>

                    <CommandRow
                        label="Production build"
                        command={project.build.command}
                        hint={
                            project.build.command &&
                            project.build.command === project.run.command
                                ? "The backend reported the same command for build and run."
                                : null
                        }
                    />

                    <CommandRow
                        label="Development run"
                        command={project.run.command}
                    />

                    {project.run.extras.map((command) => (
                        <CommandRow
                            key={command}
                            label="Additional step"
                            command={command}
                        />
                    ))}
                </div>
            ) : null}

            {/* ------------------------------------------------- */}
            {/* Errors and repairs */}
            {/* ------------------------------------------------- */}

            {hasErrors || resolvedErrors.length > 0 || project.fixAttempts > 0 ? (
                <div className="prc-problems">
                    {project.fixAttempts > 0 ? (
                        <p className="prc-repairs">
                            <Hammer
                                size={14}
                                aria-hidden="true"
                            />
                            {`${project.fixAttempts} repair attempt${
                                project.fixAttempts === 1 ? "" : "s"
                            } reported by the backend`}
                        </p>
                    ) : null}

                    {hasErrors ? (
                        <>
                            <button
                                type="button"
                                className="prc-errors-toggle"
                                aria-expanded={showErrors}
                                aria-controls={errorsId}
                                onClick={() =>
                                    setShowErrors((previous) =>
                                        !previous
                                    )
                                }
                            >
                                {showErrors ? (
                                    <ChevronDown
                                        size={14}
                                        aria-hidden="true"
                                    />
                                ) : (
                                    <ChevronRight
                                        size={14}
                                        aria-hidden="true"
                                    />
                                )}
                                {`${project.errors.length} reported error${
                                    project.errors.length === 1 ? "" : "s"
                                }`}
                            </button>

                            {showErrors ? (
                                <ul
                                    id={errorsId}
                                    className="prc-errors"
                                >
                                    {project.errors.map((error, index) => (
                                        <li key={`${error}-${index}`}>
                                            {error}
                                        </li>
                                    ))}
                                </ul>
                            ) : null}
                        </>
                    ) : null}

                    {resolvedErrors.length > 0 ? (
                        <>
                            <p className="prc-resolved-note">
                                {`${resolvedErrors.length} earlier error${
                                    resolvedErrors.length === 1
                                        ? ""
                                        : "s"
                                } repaired by a later attempt`}
                            </p>

                            {showErrors ? (
                                <ul className="prc-errors prc-errors-resolved">
                                    {resolvedErrors.map(
                                        (error, index) => (
                                            <li
                                                key={`resolved-${error}-${index}`}
                                            >
                                                {error}
                                            </li>
                                        )
                                    )}
                                </ul>
                            ) : null}
                        </>
                    ) : null}
                </div>
            ) : null}

            {/* ------------------------------------------------- */}
            {/* Files */}
            {/* ------------------------------------------------- */}

            {project.filesCreated.length > 0 ? (
                <div className="prc-files">
                    <span className="prc-section-label">
                        Files created
                    </span>

                    <ProjectFileList
                        files={project.filesCreated}
                        location={project.location}
                    />
                </div>
            ) : null}

            {/* ------------------------------------------------- */}
            {/* Open the project, only when the backend gave a
                reachable URL */}
            {/* ------------------------------------------------- */}

            {project.url ? (
                <footer className="prc-actions">
                    <a
                        className="prc-open"
                        href={project.url}
                        target="_blank"
                        rel="noreferrer noopener"
                    >
                        <ExternalLink
                            size={14}
                            aria-hidden="true"
                        />
                        Open project
                        {project.port ? ` (port ${project.port})` : ""}
                    </a>
                </footer>
            ) : null}

            {elapsed !== null && elapsed !== undefined ? (
                <p className="prc-elapsed">
                    <Terminal
                        size={13}
                        aria-hidden="true"
                    />
                    {`Completed in ${Math.max(
                        1,
                        Math.round(elapsed / 1000)
                    )}s`}
                </p>
            ) : null}
        </section>
    );
}