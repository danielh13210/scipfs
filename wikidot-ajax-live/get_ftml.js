import { JSDOM } from 'jsdom';
import { text } from 'stream/consumers';

async function main(){
    const html_data = await text(process.stdin);
    const dom = new JSDOM(html_data);
    const { window } = dom;
    const { document } = window;
    console.log(document.body.querySelector("div.page-source").textContent);
}
main();
