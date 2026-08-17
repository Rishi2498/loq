import Editor from "@monaco-editor/react";

export default function CodeViewer({

    file

}){

    if(!file){

        return(

            <div className="empty-code">

                Select a file

            </div>

        );

    }

    return(

        <Editor

            height="100%"

            language={file.language}

            value={file.content}

            theme="vs-dark"

            options={{

                minimap:{enabled:false},

                fontSize:14,

                readOnly:true,

                scrollBeyondLastLine:false

            }}

        />

    );

}