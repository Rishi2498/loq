import { memo, useMemo } from "react";

const STEPS = [
    { name: "Planning", agents: ["Planner", "Workspace"] },
    { name: "Building", agents: ["Coder", "Validator"] },
    { name: "Testing", agents: ["Tester", "Executor"] },
    { name: "Finishing", agents: ["Reviewer", "Fixer"] },
];

function stepState(step, latest) {
    const states = step.agents.map(name => latest[name] || "");

    if (states.includes("error")) {
        return "failed";
    }

    if (states.includes("running")) {
        return "active";
    }

    if (
        states.length > 0 &&
        states.every(state => state === "success")
    ) {
        return "done";
    }

    return "waiting";
}

function SimpleProgress({ events = [] }) {
    const latest = useMemo(() => {
        const map = {};

        for (const event of events || []) {
            if (event && event.agent) {
                map[event.agent] = event.event || "";
            }
        }

        return map;
    }, [events]);

    const steps = useMemo(
        () => STEPS.map(step => ({
            name: step.name,
            state: stepState(step, latest),
        })),
        [latest]
    );

    const doneCount = steps.filter(
        step => step.state === "done"
    ).length;

    const active = steps.findIndex(
        step => step.state === "active"
    );

    const headline = useMemo(() => {
        if (doneCount >= steps.length) {
            return "Done";
        }

        if (active >= 0) {
            return `${steps[active].name}…`;
        }

        return "Building your application…";
    }, [active, doneCount, steps]);

    return (

        <div
            className="simple-progress"
            role="status"
            aria-label={`Build progress: ${headline}`}
        >

            <p className="progress-headline">{headline}</p>

            <p className="progress-step">
                Step {Math.min(doneCount + 1, steps.length)} of {steps.length}
            </p>

            <ul className="progress-steps">

                {steps.map(step => (

                    <li
                        key={step.name}
                        className={`progress-step-item step-${step.state}`}
                    >

                        <span aria-hidden="true">
                            {step.state === "done" && "✓ "}
                            {step.state === "active" && "● "}
                            {step.state === "failed" && "! "}
                            {step.state === "waiting" && "○ "}
                        </span>

                        {step.name}

                    </li>

                ))}

            </ul>

        </div>

    );
}

export default memo(SimpleProgress);
