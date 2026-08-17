export default function Tabs({

    files=[],

    active,

    setActive

}){

    return(

        <div className="tabs">

            {

                files.map(file=>(

                    <button

                        key={file.path}

                        className={

                            active===file.path

                            ?"tab active"

                            :"tab"

                        }

                        onClick={()=>setActive(file.path)}

                    >

                        {file.name}

                    </button>

                ))

            }

        </div>

    );

}