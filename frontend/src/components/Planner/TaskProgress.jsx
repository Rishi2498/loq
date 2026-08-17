import "./Planner.css";

export default function TaskProgress({

    phases=[]

}){

    return(

        <div className="task-list">

            {phases.map((phase)=>

                phase.tasks.map(task=>(

                    <div
                        className="task-card"
                        key={task.id}
                    >

                        <h4>

                            {task.title}

                        </h4>

                        <p>

                            {task.description}

                        </p>

                        <span>

                            {task.agent}

                        </span>

                    </div>

                ))

            )}

        </div>

    );

}