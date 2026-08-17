import "./Dashboard.css";

export default function ProjectCard({ project }) {

    return (

        <div className="card">

            <h3>

                📁 {project.name}

            </h3>

            <p>

                Framework : {project.framework}

            </p>

            <p>

                Language : {project.language}

            </p>

            <p>

                Files : {project.files}

            </p>

        </div>

    );

}