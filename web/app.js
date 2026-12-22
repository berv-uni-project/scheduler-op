import { createRouter } from "./router.js";
import * as home from "./views/home.js";
import * as job from "./views/job.js";
import * as about from "./views/about.js";

const routes = [
  { path: "/", view: home },
  { path: "/jobs/:id", view: job },
  { path: "/about", view: about },
];

createRouter(document.getElementById("app"), routes).start();
