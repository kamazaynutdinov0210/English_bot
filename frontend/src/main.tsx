import React from "react";
import ReactDOM from "react-dom/client";
import App from "./App";
import "./styles.css";
import "./assets/fonts/fonts.css";
import "./theme/midnight.css";
import "./theme/screens.css";
import "./theme/art.css";

ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode><App /></React.StrictMode>,
);
