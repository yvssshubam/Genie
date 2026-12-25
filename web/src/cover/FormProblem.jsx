export default function FormProblem({ problem }) {
  return (
    problem && (
      <p className="warning" role="alert">
        {problem.message}
      </p>
    )
  )
}
