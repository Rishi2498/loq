export default function StatsCard({

    stats

}){

    return(

        <div className="card">

            <h3>

                📊 Statistics

            </h3>

            <p>

                Tasks : {stats.tasks}

            </p>

            <p>

                Agents : {stats.agents}

            </p>

            <p>

                Runtime : {stats.runtime}

            </p>

        </div>

    );

}