import Axios from 'axios';

export async function postCustomerBRDApproval(ticketNumber, documentType, submissionActionValue) {
  try {
    const response = await Axios.post(
      `${import.meta.env.VITE_API_URL}/Ticket/UpdateCustomerSubmitionAction`,
      {
        ticketId: ticketNumber,
        documentType: documentType,
        userId : Number(localStorage.getItem('userId')),
        submissionAction: submissionActionValue
      },
      {
        headers: {
          'Content-Type': 'application/json',
          Authorization: 'Bearer ' + localStorage.getItem('token'),
        },
      }
    );

    return {
      success: response.data?.success ?? true,
      message: response.data?.message || 'Customer submission action updated successfully.',
      ...response.data,
    };
  } catch (error) {
    console.error('Error during updating Customer submission action:', error);
    return {
      success: false,
      message: error.response?.data?.message || 'An error occurred during update. Please try again.',
    };
  }
}
