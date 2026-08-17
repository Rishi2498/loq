export default function HealthCard({ health }) {

    return (

        <div className="card">

            <h3>

                ❤️ Project Health

            </h3>

            <p>

                Status : {health.status}

            </p>

            <p>

                Tests : {health.tests}

            </p>

            <p>

                Coverage : {health.coverage}

            </p>

        </div>

    );

}