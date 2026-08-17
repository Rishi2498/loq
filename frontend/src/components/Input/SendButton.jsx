import { SendHorizontal } from "lucide-react";

export default function SendButton({

    onClick,

    disabled

}){

    return(

        <button

            className="send-button"

            disabled={disabled}

            onClick={onClick}

        >

            <SendHorizontal size={18}/>

        </button>

    );

}