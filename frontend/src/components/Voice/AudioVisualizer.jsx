export default function AudioVisualizer({ active }) {

    if (!active) return null;

    return (

        <div className="bars">

            {[...Array(12)].map((_, i) => (

                <span

                    key={i}

                    className="bar"

                    style={{
                        animationDelay: `${i * 0.1}s`
                    }}

                />

            ))}

        </div>

    );

}