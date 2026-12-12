import { JSDOM } from 'jsdom';
import { text } from 'stream/consumers';
import * as acorn from "acorn";
import * as walk from "acorn-walk";

async function main(){
    const html_data = await text(process.stdin);
    const dom = new JSDOM(html_data);
    const { window } = dom;
    const { document } = window;
    const scripts=document.querySelectorAll("script");
    for (const script of Array.from(scripts)){
        const ast=acorn.parse(script.textContent,{ecmaVersion: "latest", sourceType: script.type=="module"?"module":"script"});
        const objects = [];
        walk.simple(ast, {
            Property(node) {
                if(node.key.name=="data" && node.value.type=="ObjectExpression"){
                    const wikitext_node=node.value.properties.filter((node)=>node.key.name=="wikitext")[0];
                    if(wikitext_node){
                        console.log(wikitext_node.value.value);
                    }
                    const page_node=node.value.properties.filter((node)=>node.key.name=="page")[0];
                    if(page_node){
                        const creation_node=page_node.value.properties.filter((node)=>node.key.name=="created_at")[0];
                        if(creation_node){
                            console.log("..CREATION: "+creation_node.value.value);
                        }
                    }
                }
            },
        });
    }
}
main();
