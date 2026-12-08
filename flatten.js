import { JSDOM } from 'jsdom';
import { text } from 'stream/consumers';

const clearance_strings=[null,"UNRESTRICTED","RESTRICTED","CONFIDENTIAL","SECRET","TOP-SECRET","COSMIC TOP-SECRET"];
function filter_modules(html){
    const license_matcher=/\[\[include (?::[^\]]*:)component:license-box.*\]\].*?\[\[include (?::[^\]]*:)component:license-box-end\]\]/g;
    html=html.replaceAll(license_matcher,""); // immersivity requires removing this - copyright still belongs to the authors!

    const css_matcher=/\[\[[ \t]*module[ \t]+\S+[ \t]*\]\].*?\[\[\/module\]\]/g;
    html=html.replaceAll(css_matcher,"");

    const block_regex=/\[\[(.*?)\]\]/g;
    const result = html.replace(block_regex, (_, module_text) => {
        if(module_text.startsWith("include")){
            module_text=module_text.slice(8).replaceAll("<br>","\n");
            let blocks=module_text.split("|").map((s)=>s.trim());
            let module_id=blocks[0];
            let args={};
            blocks.slice(1).forEach(block => {
                let [left, right]=block.split("=");
                args[left.trim()]=right.trim();
            });
            if(module_id.startsWith(":")){
                module_id=module_id.slice(module_id.slice(1).indexOf(":")+2); // strip namespace
            }
            switch(module_id){
                case "component:object-warning-box-source":
                    return "<strong>"+args["text-top"]+"</strong><br>"+args["text-bottom"]+"<br>"+args["object-number"];
                case "component:anomaly-class-bar-source":
                    let topleft="ITEM#: "+args["item-number"];
                    let clearance_string=clearance_strings[Number(args["clearance"])]
                    let result=topleft+' '.repeat(50-topleft.length)+"LEVEL"+args["clearance"]+"\n"+' '.repeat(50)+clearance_string+"\n";
                    let containment_class=args["container-class"].toUpperCase();
                    result+="CONTAINMENT CLASS: "+' '.repeat(6)+"DISRUPTION CLASS:\n"+containment_class+' '.repeat(25-containment_class.length)+args['disruption-class'].toUpperCase()+'\n';
                    if(containment_class=="ESOTERIC"){
                        let secondary_class=args['secondary-class'].toUpperCase();
                      	result+="SECONDARY CLASS: "+' '.repeat(8)+"RISK CLASS:\n"+secondary_class+' '.repeat(25-secondary_class.length)+args['risk-class'].toUpperCase();
                    } else {
                        result+=' '.repeat(25)+"RISK CLASS:\n"+' '.repeat(25)+args['risk-class'].toUpperCase();
                    }
                    return result;
            }
        }
        return "";
    });
    return result;
}

function parseDocument(element) {
    function process_container(container,level,spacing){
        let elements=Array.from(container.childNodes)
            .map((child)=>flatten_node(child,level+1))
            .filter((text)=>text.length>0);
        return elements.join(spacing);
    }

    function count_nesting(element) {
        let count=0;
        while(element.parentElement!=null){
            element=element.parentElement;
            if(element.tagName.toLowerCase()=="ol"||element.tagName.toLowerCase()=="ul") {
                count++;
            }
        }
        return count;
    }

    function count_list_elements(element) {
        let countBefore = 0;
        let prev = element.previousElementSibling;

        while (prev !== null) {
            if (prev.tagName === "LI") {
                countBefore++;
            }
            prev = prev.previousElementSibling;
        }
        return countBefore + 1;
    }

    function flatten_node(element,level){
        if(element.tagName){
            var tagName=element.tagName.toLowerCase();
        } else {
            var tagName=null;
        }

        if(element.nodeType==1 && tagName=="body"){
            return process_container(element,level,"\n\n");
        } else if (element.nodeType==1 && tagName=="div"){
            if (level==1 && element.classList.contains("footer-wikiwalk-nav")){
                return "";
            } else {
                return process_container(element,level,"\n\n");
            }
        } else if (element.nodeType==1 && tagName=="strong") {
            return "**"+process_container(element,level,"")+"**";
        } else if (element.nodeType==1 && tagName=="em") {
            return "*"+process_container(element,level,"")+"*";
        } else if (element.nodeType==1 && (tagName=="p"||(tagName=="span"&&!element.classList.contains("wj-footnote-ref-tooltip")))) {
            return process_container(element,level,"");
        } else if (element.nodeType==1 && tagName=="br"){
            let parentTagName=element.parentElement.tagName.toLowerCase();
            if(parentTagName=="p"||parentTagName=="span") return "\n\n";
            else return "\u200c";
        } else if (element.nodeType==1 && tagName=="blockquote") {
            return "```\n"+process_container(element,level,"").trim()+"\n```";
        } else if (element.nodeType==1 && (tagName=="wj-footnote-ref-marker"||tagName=="sup")){
            return "<sup>"+process_container(element,level,"")+"</sup>";
        } else if (element.nodeType==1 && tagName=="sub"){
            return "<sub>"+process_container(element,level,"")+"</sub>";
        } else if (element.nodeType==1 && (tagName=="ol"||tagName=="ul")){
            return process_container(element,level,"\n\n");
        } else if (element.nodeType==1 && tagName=="li"){
            let indentation=(count_nesting(element)-1)*2;
            let processed_text=process_container(element,level,"\n");
            let lines=processed_text.split("\n");
            processed_text=lines.map((line,index)=>(index>0)?'  '+line:line).join('\n');
            let result;
            if(element.parentElement.tagName.toLowerCase()=="ol"){
                let number=count_list_elements(element);
                result=number+". "+processed_text;
            } else {
                result="* "+processed_text;
            }
            lines=result.split("\n");
            result=lines.map((line)=>' '.repeat(indentation)+line).join("\n");
            return result;
        } else if (element.nodeType==1 && tagName=="a"){
            return process_container(element,level,"");
        } else if (element.nodeType==1 && tagName.match(/^h\d+$/)) {
            return "#".repeat(tagName.slice(1))+" "+process_container(element,level,"");
        } else if (element.nodeType==3){
            return element.textContent;
        } else {
            return "";
        }
    }
    return flatten_node(element,0).replace(/^\n+|\n+$/g, "");
}

async function main(){
    const html_data = await text(process.stdin);
    const clean_html=filter_modules(html_data);
    const dom = new JSDOM(clean_html);
    const { window } = dom;
    const { document } = window;
    console.log(parseDocument(document.body));
}
main();
