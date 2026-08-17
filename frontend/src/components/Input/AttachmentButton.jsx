import { Paperclip } from "lucide-react";

export default function AttachmentButton({ onClick }) {

    return (

        <button
            className="tool-button"
            onClick={onClick}
        >

            <Paperclip size={20}/>

        </button>

    );

}