import { motion, useReducedMotion } from "framer-motion";
import { memo } from "react";

import StatusBadge, { stageLabel } from "../ui/StatusBadge";
import Tooltip from "../ui/Tooltip";
import { STAGE_STATUS } from "../../lib/pipeline";
import { formatSeconds } from "../../lib/console";

/**
 * Live pipeline timeline.
 *
 * Every row is a stage the backend actually reported. Stages are never
 * promoted to "completed" because the request finished: a stage that
 * reported nothing stays absent, or is shown as waiting while a run is
 * in flight. Repair agents that appear in the stream are rendered
 * inline in the order the backend produced them.
 */

const TIMELINE_MOTION = {
    initial: { opacity: 0, y: 4 },
    animate: { opacity: 1, y: 0 },
    exit: { opacity: 0 },
};

function AgentTimeline({
    stages,
    summary,
    running,
    buffered,
    error,
}) {
    const reduceMotion = useReducedMotion();

    if (!stages.length) {
        return (
            <section
                className="panel timeline-panel is-empty"
                aria-label="Agent pipeline"
            >
                <PanelHeader
                    title="Agent pipeline"
                    subtitle={
                        running
                            ? "Waiting for the first agent event from the backend"
                            : "No agent events have been reported yet"
                    }
                />

                <div className="panel-empty">
                    <p>
                        {running
                            ? "LoqAI is executing the workflow. Agent lifecycle events arrive from POST /api/generate-stream and appear here as they are received."
                            : "Submit a task and the planner, workspace, coder, validator, tester, executor and reviewer stages will be listed here with the status each one reported."}
                    </p>
                </div>
            </section>
        );
    }

    return (
        <section
            className="panel timeline-panel"
            aria-label="Agent pipeline"
        >
            <PanelHeader
                title="Agent pipeline"
                subtitle={`${summary.completed} of ${summary.total} stages completed`}
                stats={
                    <>
                        {summary.running > 0 && (
                            <span className="panel-stat panel-stat-active">
                                {summary.running} running
                            </span>
                        )}

                        {summary.failed > 0 && (
                            <span className="panel-stat panel-stat-danger">
                                {summary.failed} failed
                            </span>
                        )}

                        {summary.skipped > 0 && (
                            <span className="panel-stat">
                                {summary.skipped} skipped
                            </span>
                        )}

                        {summary.attempts > summary.total &&
                            summary.total > 0 && (
                                <span className="panel-stat">
                                    {summary.attempts} attempts
                                </span>
                            )}

                        {summary.totalDuration != null && (
                            <span className="panel-stat">
                                {formatSeconds(
                                    summary.totalDuration
                                )}{" "}
                                agent time
                            </span>
                        )}
                    </>
                }
            />

            {buffered && (
                <p className="panel-notice">
                    The backend completes the workflow before
                    flushing its event buffer, so these stages were
                    reported together when the response was sent.
                </p>
            )}

            <ol className="timeline">
                {stages.map((stage) => (
                    <TimelineRow
                        key={stage.name}
                        stage={stage}
                        reduceMotion={reduceMotion}
                    />
                ))}
            </ol>

            {error && (
                <p className="panel-error" role="alert">
                    {error}
                </p>
            )}
        </section>
    );
}

function TimelineRow({ stage, reduceMotion }) {
    const active = stage.status === STAGE_STATUS.RUNNING;

    const Component = reduceMotion ? "li" : motion.li;

    const componentProps = reduceMotion
        ? {}
        : { ...TIMELINE_MOTION, transition: { duration: 0.18 } };

    return (
        <Component
            className={`timeline-row timeline-row-${stage.status}`}
            {...componentProps}
        >
            <span
                className="timeline-rail"
                aria-hidden="true"
            >
                <span className="timeline-node" />
            </span>

            <div className="timeline-body">
                <div className="timeline-head">
                    <span className="timeline-name">
                        {stage.name}
                    </span>

                    <StatusBadge
                        stageStatus={stage.status}
                        label={stageLabel(stage.status)}
                        size="sm"
                    />

                    {stage.duration != null && (
                        <Tooltip
                            label={`Reported by the backend as ${formatSeconds(stage.duration)}`}
                        >
                            <span className="timeline-duration">
                                {formatSeconds(stage.duration)}
                            </span>
                        </Tooltip>
                    )}

                    {stage.attempts > 1 && (
                        <span className="timeline-attempts">
                            attempt {stage.attempts}
                        </span>
                    )}
                </div>

                <p className="timeline-description">
                    {stage.message || stage.description}
                </p>
            </div>

            {active && !reduceMotion && (
                <span
                    className="timeline-pulse"
                    aria-hidden="true"
                />
            )}
        </Component>
    );
}

export function PanelHeader({
    title,
    subtitle,
    stats,
    actions,
}) {
    return (
        <div className="panel-header">
            <div className="panel-heading">
                <h2 className="panel-title">{title}</h2>

                {subtitle && (
                    <p className="panel-subtitle">{subtitle}</p>
                )}
            </div>

            <div className="panel-header-right">
                {stats && <div className="panel-stats">{stats}</div>}

                {actions}
            </div>
        </div>
    );
}

export default memo(AgentTimeline);
