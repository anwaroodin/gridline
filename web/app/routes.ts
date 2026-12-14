import { type RouteConfig, index, route } from "@react-router/dev/routes";

export default [
  index("routes/home.tsx"),
  route("projects", "routes/projects.tsx"),
  route("project", "routes/project.tsx"),
  route("method", "routes/method.tsx"),
  route("*", "routes/not-found.tsx"),
] satisfies RouteConfig;
