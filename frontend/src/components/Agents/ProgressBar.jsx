export default function ProgressBar({ progress = 0 }) {

    return (

        <div className="progress">

            <div

                className="progress-fill"

                style={{

                    width: `${progress}%`

                }}

            />

        </div>

    );

}