import { JSDOM } from 'jsdom';
import { text } from 'stream/consumers';

async function main(){
    const html_data = await text(process.stdin);
    const dom = new JSDOM(html_data);
    const { window } = dom;
    const { document } = window;
    const rows=document.body.querySelectorAll("table.page-history > tbody > tr");
    const last_row=Array.from(rows).at(-1);
    const columns=last_row.querySelectorAll("td");
    const date_cell=Array.from(columns).at(5);
    const class_list=Array.from(date_cell.querySelector("span").classList);
    const unix_time_of_creation=Array.from(class_list)
        .filter((cls)=>cls.startsWith("time_"))
        .map((cls)=>Number.parseInt(cls.slice(5)))[0];
    const time=new Date(unix_time_of_creation*1000).toISOString();
    console.log(time);
}
main();
