import "./Workspace.css";

export default function FileExplorer({

    files=[],

    onSelect

}){

    return(

        <div className="explorer">

            <h3>Workspace</h3>

            {

                files.map(file=>(

                    <div

                        key={file.path}

                        className="file-item"

                        onClick={()=>onSelect(file)}

                    >

                        📄 {file.name}

                    </div>

                ))

            }

        </div>

    );

}