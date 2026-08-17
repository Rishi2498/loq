import "./Planner.css";

export default function PhaseTimeline({

    phases=[]

}){

    return(

        <div className="timeline">

            {phases.map((phase,index)=>(

                <div
                    className="phase"
                    key={index}
                >

                    <div className="circle">

                        {phase.phase}

                    </div>

                    <div>

                        <h4>

                            {phase.name}

                        </h4>

                    </div>

                </div>

            ))}

        </div>

    );

}