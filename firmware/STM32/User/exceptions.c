/* Fault vectors use the startup assembly default trap. Peripherals implement
 * their IRQs in main.c; unused nonfault core vectors return immediately. */
void NMI_Handler(void) {}
void SVC_Handler(void) {}
void DebugMon_Handler(void) {}
void PendSV_Handler(void) {}
void SysTick_Handler(void) {}
