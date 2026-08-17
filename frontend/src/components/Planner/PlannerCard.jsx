import "./Planner.css";

export default function PlannerCard({

    plan

}){

    if(!plan) return null;

    return(

        <div className="planner-card">

            <h2>

                📋 Execution Plan

            </h2>

            <p>

                <strong>Goal:</strong>

                {plan.goal}

            </p>

            <p>

                <strong>Summary:</strong>

                {plan.summary}

            </p>

            <p>

                <strong>Complexity:</strong>

                {plan.overall_complexity}

            </p>

            <p>

                <strong>Duration:</strong>

                {plan.estimated_duration}

            </p>

        </div>

    );

}