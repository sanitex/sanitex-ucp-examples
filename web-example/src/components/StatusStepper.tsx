import { ORDER_STEPS } from "@/lib/ucp/order-status";

// Horizontal order-status stepper (icons connected by dashes), like epromo.lt.
export function StatusStepper({ activeStep }: { activeStep: number }) {
  return (
    <div className="flex items-start justify-between">
      {ORDER_STEPS.map((step, i) => {
        const done = i <= activeStep;
        return (
          <div key={step.key} className="flex flex-1 items-start">
            <div className="flex flex-1 flex-col items-center gap-1.5 text-center">
              <span
                className={`flex h-11 w-11 items-center justify-center rounded-full text-lg ${
                  done ? "bg-gray-900 text-white" : "bg-gray-100 text-gray-300"
                }`}
              >
                {step.icon}
              </span>
              <span className={`text-[11px] ${done ? "text-gray-700" : "text-gray-400"}`}>
                {step.label}
              </span>
            </div>
            {i < ORDER_STEPS.length - 1 && (
              <span
                className={`mt-5 h-px flex-1 ${i < activeStep ? "bg-gray-900" : "bg-gray-200"}`}
              />
            )}
          </div>
        );
      })}
    </div>
  );
}
